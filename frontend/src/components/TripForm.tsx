import { useId, useState } from 'react'

import type { ApiError } from '../api/client'
import type { Interval, Place, TripRequest } from '../api/types'
import { nextFullHour, timezoneName, toInputValue } from '../lib/format'
import { EXAMPLE_TRIPS } from '../lib/examples'
import { PlaceInput } from './PlaceInput'

const INTERVALS: Interval[] = [10, 25, 50]
const FORECAST_DAYS = 15

interface Props {
  initial: TripRequest | null
  loading: boolean
  error: ApiError | null
  onSubmit(trip: TripRequest): void
}

export function TripForm({ initial, loading, error, onSubmit }: Props) {
  const id = useId()
  const [origin, setOrigin] = useState<Place | null>(initial?.origin ?? null)
  const [destination, setDestination] = useState<Place | null>(initial?.destination ?? null)
  const [chosenDeparture, setChosenDeparture] = useState(initial?.departure ?? '')
  const [load, setLoad] = useState(initial ? String(initial.load_lb) : '')
  const [interval, setInterval] = useState<Interval>(initial?.interval_miles ?? 25)
  const [restBreaks, setRestBreaks] = useState(initial?.rest_breaks ?? true)
  const [now] = useState(() => new Date())
  const [attempted, setAttempted] = useState(false)

  // Until the driver picks a time, suggest the next full hour on the origin's clock.
  const departure = chosenDeparture || nextFullHour(now, origin?.timezone)
  const lastDay = new Date(now.getTime() + FORECAST_DAYS * 86_400_000)
  const problems: Record<string, string | undefined> = { ...error?.fields }
  if (attempted && !origin) problems.origin = 'Choose a place from the list.'
  if (attempted && !destination) problems.destination = 'Choose a place from the list.'
  if (attempted && !load.trim()) problems.load_lb = 'Enter the load weight in pounds.'

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    setAttempted(true)
    if (!origin || !destination || !load.trim()) return
    onSubmit({
      origin,
      destination,
      departure,
      load_lb: Number(load),
      interval_miles: interval,
      rest_breaks: restBreaks,
    })
  }

  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <PlaceInput label="Origin" value={origin} error={problems.origin} onChange={setOrigin} />
      <PlaceInput
        label="Destination"
        value={destination}
        error={problems.destination}
        onChange={setDestination}
      />
      <div className="field-row">
        <div className="field">
          <label htmlFor={`${id}-departure`}>
            Departure {origin && <small>{timezoneName(origin.timezone)}</small>}
          </label>
          <input
            id={`${id}-departure`}
            type="datetime-local"
            value={departure}
            min={toInputValue(now, origin?.timezone)}
            max={toInputValue(lastDay, origin?.timezone)}
            aria-invalid={Boolean(problems.departure)}
            onChange={(event) => setChosenDeparture(event.target.value)}
          />
          {problems.departure && <p className="field-problem">{problems.departure}</p>}
        </div>
        <div className="field">
          <label htmlFor={`${id}-load`}>
            Load weight <small>lb</small>
          </label>
          <input
            id={`${id}-load`}
            type="number"
            inputMode="numeric"
            min={0}
            max={80000}
            step={500}
            placeholder="e.g. 42000"
            value={load}
            aria-invalid={Boolean(problems.load_lb)}
            onChange={(event) => setLoad(event.target.value)}
          />
          {problems.load_lb && <p className="field-problem">{problems.load_lb}</p>}
        </div>
      </div>
      <fieldset className="interval">
        <legend>Check the weather every</legend>
        {INTERVALS.map((option) => (
          <label key={option}>
            <input
              type="radio"
              name={`${id}-interval`}
              checked={interval === option}
              onChange={() => setInterval(option)}
            />
            <span>{option} mi</span>
          </label>
        ))}
      </fieldset>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={restBreaks}
          onChange={(event) => setRestBreaks(event.target.checked)}
        />
        <span>
          Include legal rest stops
          <small>30 min after 8 h of driving, 10 h after 11 h</small>
        </span>
      </label>
      {error && (
        <p className="form-error" role="alert">
          {error.message}
        </p>
      )}
      <button type="submit" className="primary" disabled={loading}>
        {loading ? 'Comparing routes' : 'Compare routes'}
      </button>
      {!initial && !loading && (
        <div className="examples">
          <span>Try a trip:</span>
          {EXAMPLE_TRIPS.map((example) => (
            <button
              key={example.name}
              type="button"
              onClick={() =>
                onSubmit({
                  ...example.trip,
                  departure: nextFullHour(new Date(), example.trip.origin.timezone),
                })
              }
            >
              {example.name}
            </button>
          ))}
        </div>
      )}
    </form>
  )
}
