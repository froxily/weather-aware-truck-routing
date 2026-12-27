import { memo } from 'react'

import type { Checkpoint, RestStop, TripRoute } from '../api/types'
import { clockTime, duration, shortDay, timezoneName } from '../lib/format'
import { RISK_LEVELS } from '../lib/risk'
import type { CheckpointRef } from '../map/mapView'
import { RiskChip } from './RiskChip'

interface Props {
  route: TripRoute
  selectedIndex: number | null
  onSelect(checkpoint: CheckpointRef): void
}

type Row = { mile: number } & ({ checkpoint: Checkpoint; index: number } | { stop: RestStop })

/** Every checkpoint of one route in driving order, with the rest stops in between. */
export const CheckpointList = memo(function CheckpointList({ route, selectedIndex, onSelect }: Props) {
  const rows: Row[] = [
    ...route.checkpoints.map((checkpoint, index) => ({ mile: checkpoint.mile, checkpoint, index })),
    ...route.stops.map((stop) => ({ mile: stop.mile, stop })),
  ].sort((a, b) => a.mile - b.mile)

  return (
    <section className="checkpoints" aria-label={`Checkpoints on route ${route.id}`}>
      <h2>Checkpoints on Route {route.id}</h2>
      <p>Wind in mph, rain and snow in inches per hour.</p>
      <ol>
        {rows.map((row) =>
          'stop' in row ? (
            <li key={`stop-${row.mile}`} className="rest-row">
              Rest {duration(row.stop.minutes)} near mile {Math.round(row.mile)}
            </li>
          ) : (
            <li key={row.index}>
              <button
                type="button"
                aria-pressed={row.index === selectedIndex}
                style={{ '--level': RISK_LEVELS[row.checkpoint.level].color } as React.CSSProperties}
                onClick={() => onSelect({ routeId: route.id, index: row.index })}
              >
                <span className="mile">
                  <small>Mile</small>
                  {Math.round(row.mile)}
                </span>
                <span>
                  <b>
                    {clockTime(row.checkpoint.arrival, row.checkpoint.timezone)}{' '}
                    {timezoneName(row.checkpoint.timezone, new Date(row.checkpoint.arrival))}
                  </b>
                  <small>{shortDay(row.checkpoint.arrival, row.checkpoint.timezone)}</small>
                </span>
                <span>
                  <RiskChip level={row.checkpoint.level} />
                  <small>{weatherText(row.checkpoint)}</small>
                </span>
              </button>
            </li>
          ),
        )}
      </ol>
    </section>
  )
})

function weatherText({ wind_mph, rain_in_hr, snow_in_hr }: Checkpoint): string {
  const parts = [`Wind ${wind_mph}`]
  if (rain_in_hr > 0) parts.push(`rain ${rain_in_hr}`)
  if (snow_in_hr > 0) parts.push(`snow ${snow_in_hr}`)
  return parts.join(', ')
}
