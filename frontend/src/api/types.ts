/** The shapes the Django API sends and expects. Map points are [longitude, latitude]. */

export type LonLat = [number, number]

/** 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel */
export type RiskLevel = 0 | 1 | 2 | 3 | 4

export type Interval = 10 | 25 | 50
export type Condition = 'wind' | 'rain' | 'snow'
export type LayerName = 'risk' | Condition

export interface Place {
  label: string
  lat: number
  lon: number
  timezone: string
}

export interface TripRequest {
  origin: Place
  destination: Place
  /** Wall clock time at the origin, such as 2026-12-28T08:00. */
  departure: string
  load_lb: number
  interval_miles: Interval
  rest_breaks: boolean
}

export interface Checkpoint {
  mile: number
  at: LonLat
  arrival: string
  timezone: string
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
  level: RiskLevel
  causes: Condition[]
  raised_by_load: boolean
}

export interface RestStop {
  kind: 'break' | 'sleep'
  minutes: number
  mile: number
  at: LonLat
  start: string
}

export interface TripRoute {
  id: string
  name: string
  miles: number
  drive_minutes: number
  rest_minutes: number
  travel_minutes: number
  arrival: string
  arrival_timezone: string
  average_risk: number
  worst_level: RiskLevel
  can_travel: boolean
  miles_by_level: number[]
  checkpoints: Checkpoint[]
  stretches: { level: RiskLevel; path: LonLat[] }[]
  stops: RestStop[]
  /** Truck position every 15 minutes, starting at the first slider hour. */
  track: LonLat[]
}

export interface HeatmapData {
  start: string
  hours: number
  width_miles: number
  sites: LonLat[]
  /** Scores where the whole number is the risk level. One list per hour, one score per site. */
  layers: Record<LayerName, number[][]>
}

export interface TripPlan {
  origin: string
  destination: string
  departure: string
  origin_timezone: string
  load_lb: number
  recommendation: { route: string | null; order: string[]; reason: string }
  routes: TripRoute[]
  heatmap: HeatmapData
  /** The value where Moderate, High, Severe and No Travel start. */
  rules: Record<Condition, [number, number, number, number]>
  notes: string[]
}
