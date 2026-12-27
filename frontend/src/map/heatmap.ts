/**
 * Draws the weather heatmap as a small image that the map stretches over the trip corridor.
 *
 * The slow part runs once per trip: for each pixel near a road, find the closest forecast sites and
 * how much each one counts. After that, drawing any hour is one short loop with no network call,
 * which is what keeps the slider smooth.
 */
import type { HeatmapData, LayerName, LonLat } from '../api/types'
import { boundsOf, latToMercator, mercatorToLat } from '../lib/geo'
import { RISK_LEVELS } from '../lib/risk'

const LONGEST_SIDE = 360 // pixels
const NEIGHBOURS = 6
const FADE_FROM = 0.7 // the corridor starts to fade at this share of its width
const ROAD_STEP = 2 // pixels between the points used to trace a road
const RAMP_STEPS_PER_LEVEL = 50

type Pixel = [x: number, y: number]
export type Corners = [LonLat, LonLat, LonLat, LonLat]

export interface Heatmap {
  corners: Corners
  /** Draws the weather at any hour, including between two full hours, and returns the canvas. */
  draw(hour: number, layer: LayerName): HTMLCanvasElement
}

export function createHeatmap(data: HeatmapData, routes: LonLat[][]): Heatmap {
  const grid = pixelGrid(routes, data.width_miles)
  const blend = blendSites(grid, data, routes)
  const siteScores = new Float32Array(data.sites.length)

  // The map can copy a canvas straight to the graphics card, which is faster than raw pixels.
  const canvas = document.createElement('canvas')
  canvas.width = grid.width
  canvas.height = grid.height
  const context = canvas.getContext('2d', { willReadFrequently: true })!
  const image = context.createImageData(grid.width, grid.height)

  return {
    corners: grid.corners,
    draw(hour, layer) {
      const before = Math.min(Math.floor(hour), data.hours)
      const after = Math.min(before + 1, data.hours)
      const share = shareOfNextHour(hour - before, layer)
      const [from, to] = [data.layers[layer][before], data.layers[layer][after]]
      for (let i = 0; i < siteScores.length; i++) {
        siteScores[i] = from[i] + (to[i] - from[i]) * share
      }
      paint(image.data, blend, siteScores)
      context.putImageData(image, 0, 0)
      return canvas
    },
  }
}

/**
 * How much of the next full hour to show, part of the way through an hour.
 *
 * Wind is a reading on the hour, so it changes evenly. Rain and snow are totals for the hour that
 * ends at the reading, so from a quarter past the picture is the next reading, exactly as the
 * checkpoints use it. The first quarter fades across to keep playback smooth.
 */
export function shareOfNextHour(partOfHour: number, layer: LayerName): number {
  return layer === 'wind' ? partOfHour : Math.min(partOfHour * 4, 1)
}

export interface PixelGrid {
  width: number
  height: number
  corners: Corners
  toPixel(point: LonLat): Pixel
  /** Web maps stretch towards the poles, so a mile covers more pixels further north. */
  pixelsPerMile(y: number): number
}

/** An image that covers all routes and their corridor, in the same projection as the map. */
export function pixelGrid(routes: LonLat[][], corridorMiles: number): PixelGrid {
  const [west0, south0, east0, north0] = boundsOf(routes.flat())
  const latPad = (corridorMiles * 1.05) / 69
  const lonPad = latPad / Math.cos((Math.max(Math.abs(south0), Math.abs(north0)) * Math.PI) / 180)
  const [west, south, east, north] = [west0 - lonPad, south0 - latPad, east0 + lonPad, north0 + latPad]

  const [top, bottom] = [latToMercator(north), latToMercator(south)]
  const mapWidth = ((east - west) * Math.PI) / 180
  const scale = LONGEST_SIDE / Math.max(mapWidth, top - bottom)
  const width = Math.max(2, Math.round(mapWidth * scale))
  const height = Math.max(2, Math.round((top - bottom) * scale))

  return {
    width,
    height,
    corners: [[west, north], [east, north], [east, south], [west, south]],
    toPixel: ([lon, lat]) => [
      ((lon - west) / (east - west)) * width,
      ((top - latToMercator(lat)) / (top - bottom)) * height,
    ],
    pixelsPerMile: (y) => {
      const lat = mercatorToLat(top - (y / height) * (top - bottom))
      return width / ((east - west) * 69 * Math.cos((lat * Math.PI) / 180))
    },
  }
}

interface Blend {
  /** Index of each visible pixel in the image. */
  pixels: Uint32Array
  /** 0 to 1, falling off at the edge of the corridor. */
  opacity: Float32Array
  /** For each visible pixel: NEIGHBOURS site numbers, and how much each one counts. */
  sites: Uint16Array
  weights: Float32Array
}

function blendSites(grid: PixelGrid, data: HeatmapData, routes: LonLat[][]): Blend {
  const corridor = traceCorridor(grid, routes, data.width_miles)
  const sitePixels = data.sites.map(grid.toPixel)
  const pixels: number[] = []
  corridor.forEach((share, pixel) => {
    if (share < 1) pixels.push(pixel)
  })

  const sites = new Uint16Array(pixels.length * NEIGHBOURS)
  const weights = new Float32Array(pixels.length * NEIGHBOURS)
  pixels.forEach((pixel, i) => {
    const middle: Pixel = [(pixel % grid.width) + 0.5, Math.floor(pixel / grid.width) + 0.5]
    closestSites(middle, sitePixels).forEach(([site, weight], k) => {
      sites[i * NEIGHBOURS + k] = site
      weights[i * NEIGHBOURS + k] = weight
    })
  })
  return {
    pixels: Uint32Array.from(pixels),
    opacity: Float32Array.from(pixels, (pixel) => corridorOpacity(corridor[pixel])),
    sites,
    weights,
  }
}

/**
 * For every pixel: the distance to the nearest road, as a share of the corridor width. It works
 * outward from the road, so pixels far from any road cost nothing.
 */
export function traceCorridor(grid: PixelGrid, routes: LonLat[][], widthMiles: number): Float32Array {
  const nearest = new Float32Array(grid.width * grid.height).fill(Infinity)
  for (const route of routes) {
    for (const [x, y] of walk(route.map(grid.toPixel), ROAD_STEP)) {
      const radius = widthMiles * grid.pixelsPerMile(y)
      const firstRow = Math.max(0, Math.floor(y - radius))
      const lastRow = Math.min(grid.height - 1, Math.ceil(y + radius))
      const firstColumn = Math.max(0, Math.floor(x - radius))
      const lastColumn = Math.min(grid.width - 1, Math.ceil(x + radius))
      for (let row = firstRow; row <= lastRow; row++) {
        for (let column = firstColumn; column <= lastColumn; column++) {
          const dx = column + 0.5 - x
          const dy = row + 0.5 - y
          const share = Math.sqrt(dx * dx + dy * dy) / radius
          const pixel = row * grid.width + column
          if (share < nearest[pixel]) nearest[pixel] = share
        }
      }
    }
  }
  return nearest
}

/** Points along a line at even steps, so long straight roads are covered too. */
function* walk(line: Pixel[], step: number): Generator<Pixel> {
  let untilNext = 0
  for (let i = 1; i < line.length; i++) {
    const [[ax, ay], [bx, by]] = [line[i - 1], line[i]]
    const length = Math.hypot(bx - ax, by - ay)
    while (untilNext < length) {
      const share = untilNext / length
      yield [ax + (bx - ax) * share, ay + (by - ay) * share]
      untilNext += step
    }
    untilNext -= length
  }
  yield line[line.length - 1]
}

export function corridorOpacity(shareOfWidth: number): number {
  const t = Math.min(Math.max((1 - shareOfWidth) / (1 - FADE_FROM), 0), 1)
  return t * t * (3 - 2 * t)
}

/**
 * Inverse distance weighting over the nearest sites: close sites count most, and a site's weight
 * reaches zero just as a nearer one takes its place, so the picture has no visible seams.
 */
export function closestSites([x, y]: Pixel, sites: Pixel[]): [site: number, weight: number][] {
  const count = Math.min(NEIGHBOURS + 1, sites.length)
  const nearest: { site: number; distance: number }[] = []
  let farthest = Infinity // of the sites kept so far; most sites stop at this check
  for (let site = 0; site < sites.length; site++) {
    const dx = sites[site][0] - x
    const dy = sites[site][1] - y
    const distance = dx * dx + dy * dy
    if (distance >= farthest) continue
    let slot = nearest.length
    while (slot > 0 && nearest[slot - 1].distance > distance) slot--
    nearest.splice(slot, 0, { site, distance })
    if (nearest.length > count) nearest.pop()
    if (nearest.length === count) farthest = nearest[count - 1].distance
  }

  const reach = Math.sqrt(nearest[nearest.length - 1].distance)
  const weighted = nearest.slice(0, NEIGHBOURS).map(({ site, distance }) => {
    const near = Math.max(Math.sqrt(distance), 0.01)
    return { site, weight: ((reach - near) / (reach * near)) ** 2 }
  })
  const total = weighted.reduce((sum, { weight }) => sum + weight, 0)
  if (total === 0) return [[nearest[0].site, 1]]
  return weighted.map(({ site, weight }) => [site, weight / total])
}

function paint(data: Uint8ClampedArray, blend: Blend, siteScores: Float32Array): void {
  const { pixels, opacity, sites, weights } = blend
  for (let i = 0, n = 0; i < pixels.length; i++) {
    let score = 0
    for (let k = 0; k < NEIGHBOURS; k++, n++) score += siteScores[sites[n]] * weights[n]
    const color = Math.min(Math.floor(score * RAMP_STEPS_PER_LEVEL), RAMP.length / 4 - 1) * 4
    const target = pixels[i] * 4
    data[target] = RAMP[color]
    data[target + 1] = RAMP[color + 1]
    data[target + 2] = RAMP[color + 2]
    data[target + 3] = RAMP[color + 3] * opacity[i]
  }
}

/**
 * Colour for every step of the risk scale, as red, green, blue, alpha. Each band has one colour, so
 * the edge of a colour on the map is exactly the edge of a risk level. Within a band the colour
 * grows stronger towards the next level.
 */
export const RAMP = buildRamp()

function buildRamp(): Uint8ClampedArray {
  const ramp = new Uint8ClampedArray(RISK_LEVELS.length * RAMP_STEPS_PER_LEVEL * 4)
  RISK_LEVELS.forEach(({ color }, level) => {
    const rgb = [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16))
    for (let step = 0; step < RAMP_STEPS_PER_LEVEL; step++) {
      const into = step / RAMP_STEPS_PER_LEVEL
      const alpha = level === 0 ? 0.12 + 0.4 * into : 0.6 + 0.18 * into
      ramp.set([...rgb, alpha * 255], (level * RAMP_STEPS_PER_LEVEL + step) * 4)
    }
  })
  return ramp
}
