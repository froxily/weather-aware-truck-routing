import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

import type { LayerName, TripPlan } from '../api/types'
import { CheckpointDetails } from '../components/CheckpointDetails'
import { type CheckpointRef, TripMapView } from './mapView'

interface Props {
  plan: TripPlan | null
  routeId: string | null
  checkpoint: CheckpointRef | null
  hour: number
  layer: LayerName
  onSelectRoute(routeId: string): void
  onSelectCheckpoint(checkpoint: CheckpointRef | null): void
}

/** Passes changes from React to the map. Each effect redraws only what its own values affect. */
export function TripMap({
  plan,
  routeId,
  checkpoint,
  hour,
  layer,
  onSelectRoute,
  onSelectCheckpoint,
}: Props) {
  const container = useRef<HTMLDivElement>(null)
  const view = useRef<TripMapView>(null)
  const [popupContent] = useState(() => document.createElement('div'))

  const selectRoute = useEffectEvent(onSelectRoute)
  const selectCheckpoint = useEffectEvent(onSelectCheckpoint)

  useEffect(() => {
    const created = new TripMapView(container.current!, {
      onSelectRoute: (id) => selectRoute(id),
      onSelectCheckpoint: (ref) => selectCheckpoint(ref),
      onClosePopup: () => selectCheckpoint(null),
    })
    view.current = created
    return () => created.destroy()
  }, [])

  useEffect(() => {
    if (plan) void view.current!.showPlan(plan)
  }, [plan])

  useEffect(() => {
    if (plan && routeId) void view.current!.selectRoute(routeId)
  }, [plan, routeId])

  useEffect(() => {
    if (plan) void view.current!.showHour(hour, layer)
  }, [plan, hour, layer])

  const route = plan?.routes.find((r) => r.id === checkpoint?.routeId)
  const selected = checkpoint && route?.checkpoints[checkpoint.index]

  useEffect(() => {
    if (selected) view.current!.openPopup(selected.at, popupContent)
    else view.current!.closePopup()
  }, [selected, popupContent])

  return (
    <div className="map" ref={container} role="region" aria-label="Map of the routes and weather">
      {selected &&
        createPortal(<CheckpointDetails routeId={route!.id} checkpoint={selected} />, popupContent)}
    </div>
  )
}
