import { useCallback, useEffect, useRef, useState } from 'react'

import type { LayerName, TripPlan, TripRequest } from './api/types'
import { ForecastBar } from './components/ForecastBar'
import { Results } from './components/Results'
import { TripForm } from './components/TripForm'
import { dayAndTime } from './lib/format'
import { TripMap } from './map/TripMap'
import type { CheckpointRef } from './map/mapView'
import { usePlanRequest } from './usePlanRequest'

export function App() {
  const { loading, error, request } = usePlanRequest()
  const panel = useRef<HTMLElement>(null)
  const [trip, setTrip] = useState<TripRequest | null>(null)
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [editing, setEditing] = useState(true)
  const [routeId, setRouteId] = useState<string | null>(null)
  const [checkpoint, setCheckpoint] = useState<CheckpointRef | null>(null)
  const [hour, setHour] = useState(0)
  const [layer, setLayer] = useState<LayerName>('risk')

  const compare = async (newTrip: TripRequest) => {
    setTrip(newTrip)
    const result = await request(newTrip)
    if (!result) return
    // Set together, so a selection from the last trip never meets the new plan.
    setPlan(result)
    setCheckpoint(null)
    setRouteId(result.recommendation.order[0])
    setHour(0)
    setEditing(false)
    // Start at the recommendation: the panel scrolls on a wide screen, the page on a phone.
    panel.current?.scrollTo(0, 0)
    window.scrollTo(0, 0)
  }

  const selectRoute = useCallback((id: string) => {
    setRouteId(id)
    setCheckpoint(null)
  }, [])

  /** Opens a checkpoint and moves the slider to its arrival, so the map shows that same weather. */
  const selectCheckpoint = useCallback(
    (ref: CheckpointRef | null) => {
      setCheckpoint(ref)
      const arrival = plan?.routes.find((route) => route.id === ref?.routeId)?.checkpoints[
        ref!.index
      ].arrival
      if (!ref || !plan || !arrival) return
      setRouteId(ref.routeId)
      const hours = (Date.parse(arrival) - Date.parse(plan.heatmap.start)) / 3_600_000
      if (hours <= plan.heatmap.hours) setHour(Math.min(Math.ceil(hours * 4) / 4, plan.heatmap.hours))
    },
    [plan],
  )

  return (
    <div className="app" data-stage={plan ? 'results' : 'start'}>
      <main className="panel" ref={panel}>
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          {!plan && <p>Compare three routes by weather risk, load weight and travel time.</p>}
        </header>
        {editing || !plan || !trip ? (
          <TripForm
            key={trip ? 'edit' : 'new'}
            initial={trip}
            loading={loading}
            error={error}
            onSubmit={compare}
          />
        ) : (
          <div className="trip-line">
            <p>
              <strong>
                {trip.origin.label.split(',')[0]} to {trip.destination.label.split(',')[0]}
              </strong>
              <span>{dayAndTime(plan.departure, plan.origin_timezone)}</span>
              <span>{trip.load_lb.toLocaleString('en-US')} lb load</span>
            </p>
            <button type="button" onClick={() => setEditing(true)}>
              Change trip
            </button>
          </div>
        )}
        {loading && <Waiting />}
        {plan && routeId && !loading && !error && (
          <Results
            plan={plan}
            routeId={routeId}
            checkpoint={checkpoint}
            onSelectRoute={selectRoute}
            onSelectCheckpoint={selectCheckpoint}
          />
        )}
      </main>
      <div className="stage">
        <TripMap
          plan={plan}
          routeId={routeId}
          checkpoint={checkpoint}
          hour={hour}
          layer={layer}
          onSelectRoute={selectRoute}
          onSelectCheckpoint={selectCheckpoint}
        />
        {plan && (
          <ForecastBar plan={plan} hour={hour} layer={layer} onHour={setHour} onLayer={setLayer} />
        )}
      </div>
    </div>
  )
}

function Waiting() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 15_000)
    return () => clearTimeout(timer)
  }, [])

  return (
    <div className="waiting" role="status">
      <p>
        {slow
          ? 'Still working. The free weather service limits calls per minute, so this can take up to a minute.'
          : 'Finding three routes and reading the forecast along each one. This takes about 10 seconds.'}
      </p>
      <i />
      <i />
      <i />
    </div>
  )
}
