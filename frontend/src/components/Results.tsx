import { memo } from 'react'

import type { TripPlan } from '../api/types'
import type { CheckpointRef } from '../map/mapView'
import { CheckpointList } from './CheckpointList'
import { RouteCard } from './RouteCard'

interface Props {
  plan: TripPlan
  routeId: string
  checkpoint: CheckpointRef | null
  onSelectRoute(routeId: string): void
  onSelectCheckpoint(checkpoint: CheckpointRef): void
}

export const Results = memo(function Results({
  plan,
  routeId,
  checkpoint,
  onSelectRoute,
  onSelectCheckpoint,
}: Props) {
  const { recommendation } = plan
  const ranked = recommendation.order.map((id) => plan.routes.find((route) => route.id === id)!)
  const selected = plan.routes.find((route) => route.id === routeId)!
  const fastest = Math.min(...plan.routes.map((route) => route.travel_minutes))
  const best = ranked[0]

  return (
    <>
      <section className="verdict" data-blocked={recommendation.route === null}>
        <h2>
          {recommendation.route === null
            ? 'No safe route at this time'
            : `Take Route ${best.id}, ${best.name}`}
        </h2>
        <p>{recommendation.reason}</p>
      </section>
      {plan.notes.map((note) => (
        <p key={note} className="note">
          {note}
        </p>
      ))}
      <div className="route-cards">
        {ranked.map((route) => (
          <RouteCard
            key={route.id}
            route={route}
            fastestMinutes={fastest}
            recommended={route.id === recommendation.route}
            selected={route.id === routeId}
            onSelect={onSelectRoute}
          />
        ))}
      </div>
      <CheckpointList
        route={selected}
        selectedIndex={checkpoint?.routeId === routeId ? checkpoint.index : null}
        onSelect={onSelectCheckpoint}
      />
    </>
  )
})
