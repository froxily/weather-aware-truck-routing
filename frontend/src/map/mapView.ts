/** Everything that touches the map library. React only calls the methods of TripMapView. */
import {
  type FilterSpecification,
  type GeoJSONSource,
  type ImageSource,
  type LngLatBoundsLike,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type StyleSpecification,
} from 'maplibre-gl'
import type { Feature, FeatureCollection, Geometry } from 'geojson'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import 'maplibre-gl/dist/maplibre-gl.css'

import type { LayerName, LonLat, TripPlan, TripRoute } from '../api/types'
import { boundsOf, clearestPoint, pointAtStep } from '../lib/geo'
import { duration } from '../lib/format'
import { RISK_LEVELS, riskName } from '../lib/risk'
import { createHeatmap, type Heatmap } from './heatmap'

setWorkerUrl(workerUrl)

const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron'
/** Used if the map background cannot load: the routes and the weather still matter without it. */
const PLAIN_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eef1f3' } }],
}
const LOWER_48: [LonLat, LonLat] = [[-125, 24.5], [-66.5, 49.5]]
const TRACK_STEPS_PER_HOUR = 4
const EMPTY_IMAGE =
  'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'

const INK = '#14202b'
const BLUE = '#1d4f91'

export interface CheckpointRef {
  routeId: string
  index: number
}

export interface MapEvents {
  onSelectRoute(routeId: string): void
  onSelectCheckpoint(checkpoint: CheckpointRef): void
  onClosePopup(): void
}

type Expression = ['match', ...unknown[]]

const riskColor = [
  'match',
  ['get', 'level'],
  ...RISK_LEVELS.slice(0, -1).flatMap(({ color }, level) => [level, color]),
  RISK_LEVELS[RISK_LEVELS.length - 1].color,
] as Expression as never

export class TripMapView {
  private readonly map: MapLibreMap
  private readonly ready: Promise<unknown>
  private readonly events: MapEvents
  private readonly popup = new Popup({
    offset: 12,
    maxWidth: '270px',
    focusAfterOpen: false,
    closeOnClick: false, // a click on another checkpoint moves the popup instead
  })
  private markers: Marker[] = []
  private trucks: Marker[] = []
  private plan: TripPlan | null = null
  private heatmap: Heatmap | null = null
  private tripBounds: LngLatBoundsLike | null = null

  constructor(container: HTMLElement, events: MapEvents) {
    this.events = events
    this.map = new MapLibreMap({
      container,
      style: STYLE_URL,
      bounds: LOWER_48,
      fitBoundsOptions: { padding: 20 },
      dragRotate: false,
      pitchWithRotate: false,
      attributionControl: { compact: true },
    })
    this.map.touchZoomRotate.disableRotation()
    this.map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    this.ready = this.loadStyle().then(() => this.addLayers())
    this.map.on('resize', () => this.fitTrip())
    this.map.on('movestart', (event) => {
      if (event.originalEvent) this.tripBounds = null
    })
    this.popup.on('close', () => this.events.onClosePopup())
  }

  private loadStyle(): Promise<unknown> {
    const usePlainStyle = () => this.map.setStyle(PLAIN_STYLE)
    this.map.once('error', usePlainStyle)
    return this.map.once('style.load').then(() => this.map.off('error', usePlainStyle))
  }

  destroy(): void {
    this.map.remove()
  }

  /** Draws a new trip. The heavy heatmap preparation happens here, once. */
  async showPlan(plan: TripPlan): Promise<void> {
    await this.ready
    this.plan = plan
    const paths = plan.routes.map(fullPath)
    this.heatmap = createHeatmap(plan.heatmap, paths)

    this.setData('routes', plan.routes.flatMap((route) => route.stretches.map((stretch) =>
      feature({ type: 'LineString', coordinates: stretch.path }, { route: route.id, level: stretch.level }),
    )))
    this.setData('checkpoints', plan.routes.flatMap((route) => route.checkpoints.map((checkpoint, index) =>
      feature({ type: 'Point', coordinates: checkpoint.at }, { route: route.id, index, level: checkpoint.level }),
    )))
    this.setData('stops', plan.routes.flatMap((route) => route.stops.map((stop) =>
      feature({ type: 'Point', coordinates: stop.at }, { route: route.id, text: `Rest ${duration(stop.minutes)}` }),
    )))
    this.addMarkers(plan, paths)

    this.tripBounds = boundsOf(paths.flat())
    this.map.resize()
  }

  /** Shows the whole trip, and keeps showing it on resize until the driver moves the map. */
  private fitTrip(): void {
    if (this.tripBounds) {
      this.map.fitBounds(this.tripBounds, {
        padding: this.map.getContainer().clientWidth < 600 ? 48 : 56,
        duration: 0,
      })
    }
  }

  /** Brings one route to the front and lets the others step back. */
  async selectRoute(routeId: string): Promise<void> {
    await this.ready
    const selected: FilterSpecification = ['==', ['get', 'route'], routeId]
    const others: FilterSpecification = ['!=', ['get', 'route'], routeId]
    this.map.setFilter('route-casing', selected)
    this.map.setFilter('route', selected)
    this.map.setFilter('other-route-casing', others)
    this.map.setFilter('other-route', others)
    this.map.setFilter('checkpoints', selected)
    this.map.setFilter('other-checkpoints', others)
    this.map.setFilter('stops', selected)
    for (const marker of this.markers) {
      const element = marker.getElement()
      element.classList.toggle('is-selected', element.dataset.route === routeId)
    }
  }

  /** Draws the weather and the truck positions for one moment of the slider. */
  async showHour(hour: number, layer: LayerName): Promise<void> {
    await this.ready
    if (!this.plan || !this.heatmap) return
    const source = this.map.getSource<ImageSource>('heatmap')
    source?.updateImage({
      image: this.heatmap.draw(hour, layer),
      coordinates: this.heatmap.corners,
    })
    this.plan.routes.forEach((route, i) => {
      this.trucks[i].setLngLat(pointAtStep(route.track, hour * TRACK_STEPS_PER_HOUR))
    })
  }

  openPopup(at: LonLat, content: HTMLElement): void {
    this.popup.setLngLat(at)
    if (!this.popup.isOpen()) this.popup.setDOMContent(content).addTo(this.map)
    if (!this.map.getBounds().contains(at)) this.map.easeTo({ center: at })
  }

  closePopup(): void {
    this.popup.remove()
  }

  private addLayers(): void {
    const { map } = this
    const firstLabel = map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id
    const none: FilterSpecification = ['==', ['get', 'route'], '']
    const round = { 'line-cap': 'round', 'line-join': 'round' } as const

    map.addSource('heatmap', {
      type: 'image',
      url: EMPTY_IMAGE,
      coordinates: [[-100, 41], [-99, 41], [-99, 40], [-100, 40]],
    })
    for (const id of ['routes', 'checkpoints', 'stops']) {
      map.addSource(id, { type: 'geojson', data: collection([]) })
    }

    map.addLayer(
      { id: 'heatmap', type: 'raster', source: 'heatmap', paint: { 'raster-fade-duration': 0 } },
      firstLabel,
    )
    const line = (id: string, color: string | typeof riskColor, width: number, opacity = 1) =>
      map.addLayer(
        {
          id,
          type: 'line',
          source: 'routes',
          filter: none,
          layout: round,
          paint: { 'line-color': color, 'line-width': width, 'line-opacity': opacity },
        },
        firstLabel,
      )
    line('other-route-casing', '#ffffff', 6)
    line('other-route', riskColor, 3, 0.75)
    line('route-casing', INK, 9)
    line('route', riskColor, 5)

    const dot = (id: string, radius: number, stroke: string) =>
      map.addLayer({
        id,
        type: 'circle',
        source: 'checkpoints',
        filter: none,
        paint: {
          'circle-color': riskColor,
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, radius * 0.6, 7, radius],
          'circle-stroke-color': stroke,
          'circle-stroke-width': 1.5,
        },
      })
    dot('other-checkpoints', 4, '#ffffff')
    dot('checkpoints', 6.5, INK)

    map.addLayer({
      id: 'stops',
      type: 'symbol',
      source: 'stops',
      filter: none,
      layout: {
        'text-field': ['get', 'text'],
        'text-font': ['Noto Sans Bold'],
        'text-size': 12,
        'text-offset': [0, 1.1],
        'text-anchor': 'top',
      },
      paint: { 'text-color': BLUE, 'text-halo-color': '#ffffff', 'text-halo-width': 2 },
    })

    for (const id of ['checkpoints', 'other-checkpoints']) {
      map.on('click', id, (event) => {
        const { route, index } = event.features![0].properties
        event.preventDefault()
        this.events.onSelectCheckpoint({ routeId: route, index })
      })
    }
    map.on('click', 'other-route-casing', (event) => {
      if (!event.defaultPrevented) this.events.onSelectRoute(event.features![0].properties.route)
    })
    for (const id of ['checkpoints', 'other-checkpoints', 'other-route-casing']) {
      map.on('mouseenter', id, () => (map.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', id, () => (map.getCanvas().style.cursor = ''))
    }
  }

  /** Names of both ends, a truck on each route, and a summary label where the routes are far apart. */
  private addMarkers(plan: TripPlan, paths: LonLat[][]): void {
    for (const marker of [...this.markers, ...this.trucks]) marker.remove()
    const [first] = plan.routes
    const start = first.checkpoints[0].at
    const end = first.checkpoints[first.checkpoints.length - 1].at

    this.trucks = plan.routes.map(() => this.addMarker(start, box('truck-marker')))
    this.markers = [
      this.addMarker(start, box('end-marker', shortName(plan.origin)), 'bottom'),
      this.addMarker(end, box('end-marker', shortName(plan.destination)), 'top'),
    ]
    plan.routes.forEach((route, i) => {
      const others = paths.filter((_, j) => j !== i).map((path) => every(path, 12))
      const at = clearestPoint(every(paths[i], 12), others)
      const element = routeLabel(route, () => this.events.onSelectRoute(route.id))
      this.markers.push(this.addMarker(at, element))
    })
  }

  private addMarker(at: LonLat, element: HTMLElement, side?: 'top' | 'bottom'): Marker {
    const gap = side === 'top' ? 10 : -10
    return new Marker({ element, anchor: side ?? 'center', offset: side ? [0, gap] : [0, 0] })
      .setLngLat(at)
      .addTo(this.map)
  }

  private setData(id: string, features: Feature[]): void {
    this.map.getSource<GeoJSONSource>(id)?.setData(collection(features))
  }
}

function box(className: string, text = ''): HTMLElement {
  const element = document.createElement('div')
  element.className = className
  element.textContent = text
  return element
}

/** "Denver, Colorado" becomes "Denver". */
const shortName = (label: string) => label.split(',')[0]

function routeLabel(route: TripRoute, onClick: () => void): HTMLElement {
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'route-label'
  button.dataset.route = route.id
  const tag = document.createElement('strong')
  tag.textContent = route.id
  const dot = document.createElement('i')
  dot.style.background = RISK_LEVELS[route.worst_level].color
  const risk = document.createElement('span')
  risk.textContent = riskName(route.worst_level)
  button.append(tag, duration(route.travel_minutes), dot, risk)
  button.setAttribute(
    'aria-label',
    `Route ${route.id}, ${duration(route.travel_minutes)}, worst risk ${riskName(route.worst_level)}`,
  )
  button.addEventListener('click', (event) => {
    event.stopPropagation()
    onClick()
  })
  return button
}

const fullPath = (route: TripRoute): LonLat[] => route.stretches.flatMap((stretch) => stretch.path)

const every = (path: LonLat[], step: number): LonLat[] => path.filter((_, i) => i % step === 0)

const feature = (geometry: Geometry, properties: object): Feature => ({
  type: 'Feature',
  geometry,
  properties: { ...properties },
})

const collection = (features: Feature[]): FeatureCollection => ({
  type: 'FeatureCollection',
  features,
})
