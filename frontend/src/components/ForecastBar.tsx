import { useEffect, useEffectEvent, useState } from 'react'

import type { LayerName, TripPlan } from '../api/types'
import { weekdayAndTime } from '../lib/format'
import { LAYERS, legendLabels, RISK_LEVELS } from '../lib/risk'

const HOURS_PER_SECOND = 4
const STEP_HOURS = 0.25

interface Props {
  plan: TripPlan
  hour: number
  layer: LayerName
  onHour(hour: number): void
  onLayer(layer: LayerName): void
}

/** The 0 to 48 hour slider, the choice of weather layer and the legend. */
export function ForecastBar({ plan, hour, layer, onHour, onLayer }: Props) {
  const { start, hours } = plan.heatmap
  const [playing, setPlaying] = usePlayback(hour, hours, onHour)
  const moment = new Date(new Date(start).getTime() + hour * 3_600_000)
  const time = weekdayAndTime(moment, plan.origin_timezone)
  const unit = LAYERS.find(({ id }) => id === layer)!.unit

  return (
    <section className="forecast-bar" aria-label="Weather forecast">
      <div className="forecast-top">
        <button
          type="button"
          className="play"
          aria-label={playing ? 'Pause' : 'Play the forecast'}
          onClick={() => setPlaying(!playing)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d={playing ? 'M7 5h4v14H7zM13 5h4v14h-4z' : 'M8 5l11 7-11 7z'} />
          </svg>
        </button>
        <p className="forecast-time">
          <strong>+{clock(hour)}</strong>
          <span>{time}</span>
        </p>
        <div className="layer-picker" role="group" aria-label="Weather layer">
          {LAYERS.map(({ id, name }) => (
            <button key={id} type="button" aria-pressed={id === layer} onClick={() => onLayer(id)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      <input
        type="range"
        min={0}
        max={hours}
        step={STEP_HOURS}
        value={hour}
        style={{ '--progress': `${(hour / hours) * 100}%` } as React.CSSProperties}
        aria-label="Hours after departure"
        aria-valuetext={`${hour} hours after departure, ${time}`}
        onChange={(event) => {
          setPlaying(false)
          onHour(Number(event.target.value))
        }}
      />
      <div className="ticks" aria-hidden="true">
        {[0, 0.25, 0.5, 0.75, 1].map((share) => (
          <span key={share}>{Math.round(hours * share)} h</span>
        ))}
      </div>
      <ol className="legend" aria-label={`Colours for ${layer}`}>
        {legendLabels(layer, plan.rules).map((label, level) => (
          <li key={label} style={{ '--level': RISK_LEVELS[level].color } as React.CSSProperties}>
            {label}
            {level === 4 && unit && ` ${unit}`}
          </li>
        ))}
      </ol>
      <p className="map-key">
        Shading is the weather at the time above. Lines and small dots are the risk when you arrive.
        Blue dots show the truck on each route.
      </p>
    </section>
  )
}

/** Hours as "5:45". */
function clock(hours: number): string {
  const minutes = Math.floor(hours * 60)
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}`
}

/** Moves the slider forward with the screen's refresh rate until the last hour. */
function usePlayback(hour: number, lastHour: number, onHour: (hour: number) => void) {
  const [playing, setPlaying] = useState(false)

  const advance = useEffectEvent((seconds: number) => {
    const next = Math.min(hour + seconds * HOURS_PER_SECOND, lastHour)
    onHour(next)
    if (next === lastHour) setPlaying(false)
  })

  useEffect(() => {
    if (!playing) return
    let last: number | null = null
    let frame = requestAnimationFrame(function step(now) {
      if (last !== null) advance((now - last) / 1000)
      last = now
      frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing])

  const toggle = (next: boolean) => {
    if (next && hour >= lastHour) onHour(0)
    setPlaying(next)
  }
  return [playing, toggle] as const
}
