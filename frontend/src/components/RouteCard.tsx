import { memo } from 'react'

import type { TripRoute } from '../api/types'
import { dayAndTime, duration, miles } from '../lib/format'
import { RISK_LEVELS } from '../lib/risk'
import { RiskChip } from './RiskChip'

interface Props {
  route: TripRoute
  fastestMinutes: number
  recommended: boolean
  selected: boolean
  onSelect(routeId: string): void
}

export const RouteCard = memo(function RouteCard({
  route,
  fastestMinutes,
  recommended,
  selected,
  onSelect,
}: Props) {
  const slower = route.travel_minutes - fastestMinutes
  return (
    <button
      type="button"
      className="route-card"
      aria-pressed={selected}
      onClick={() => onSelect(route.id)}
    >
      <span className="route-head">
        <strong className="route-tag">{route.id}</strong>
        <span className="route-name">{route.name}</span>
        {recommended && <span className="recommended">Recommended</span>}
      </span>
      <RiskStrip route={route} />
      <span className="route-facts">
        <span>
          <b>{duration(route.travel_minutes)}</b>
          <small>{slower > 0 ? `${duration(slower)} longer` : 'Fastest'}</small>
        </span>
        <span>
          <b>{miles(route.miles)}</b>
          <small>
            {duration(route.drive_minutes)} driving
            {route.rest_minutes > 0 && `, ${duration(route.rest_minutes)} rest`}
          </small>
        </span>
      </span>
      <span className="route-risk">
        <RiskChip level={route.worst_level} />
        <span>{riskMiles(route)}</span>
      </span>
      <small>
        Arrive {dayAndTime(route.arrival, route.arrival_timezone)}. Average risk{' '}
        {route.average_risk} of 4.
      </small>
    </button>
  )
})

/** The whole route as one bar, coloured by the risk of each stretch from start to end. */
function RiskStrip({ route }: { route: TripRoute }) {
  const stops = route.checkpoints.map((checkpoint, i, all) => {
    const from = i === 0 ? 0 : (all[i - 1].mile + checkpoint.mile) / 2
    const to = i === all.length - 1 ? route.miles : (checkpoint.mile + all[i + 1].mile) / 2
    const color = RISK_LEVELS[checkpoint.level].color
    return `${color} ${(from / route.miles) * 100}% ${(to / route.miles) * 100}%`
  })
  return (
    <span
      className="risk-strip"
      style={{ background: `linear-gradient(to right, ${stops.join(', ')})` }}
    />
  )
}

/** Miles above Low, worst first, such as "25 mi High, 80 mi Moderate". */
function riskMiles(route: TripRoute): string {
  const parts = route.miles_by_level
    .map((value, level) => ({ value, level }))
    .filter(({ value, level }) => level > 0 && value > 0)
    .reverse()
    .map(({ value, level }) => `${miles(value)} ${RISK_LEVELS[level].name}`)
  return parts.length ? parts.join(', ') : 'all the way'
}
