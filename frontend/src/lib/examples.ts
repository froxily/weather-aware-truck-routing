import type { Place, TripRequest } from '../api/types'

const place = (label: string, lat: number, lon: number, timezone: string): Place => ({
  label,
  lat,
  lon,
  timezone,
})

const newYork = place('New York, New York', 40.71273, -74.00602, 'America/New_York')
const portland = place('Portland, Maine', 43.65737, -70.25895, 'America/New_York')
const sanFrancisco = place('San Francisco, California', 37.77903, -122.41991, 'America/Los_Angeles')
const saltLake = place('Salt Lake City, Utah', 40.75962, -111.8868, 'America/Denver')
const dallas = place('Dallas, Texas', 32.77627, -96.79686, 'America/Chicago')
const houston = place('Houston, Texas', 29.75894, -95.3677, 'America/Chicago')

const trip = (origin: Place, destination: Place, load_lb: number, interval_miles: 10 | 25 | 50) => ({
  name: `${origin.label.split(',')[0]} to ${destination.label.split(',')[0]}`,
  trip: { origin, destination, load_lb, interval_miles, rest_breaks: true } as Omit<
    TripRequest,
    'departure'
  >,
})

/** A mountain crossing, a coastal trip and a short flat one. */
export const EXAMPLE_TRIPS = [
  trip(sanFrancisco, saltLake, 42_000, 25),
  trip(newYork, portland, 35_000, 10),
  trip(dallas, houston, 44_000, 10),
]
