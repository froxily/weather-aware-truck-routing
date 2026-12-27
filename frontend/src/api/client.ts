import type { Place, TripPlan, TripRequest } from './types'

export class ApiError extends Error {
  readonly fields: Record<string, string>

  constructor(message: string, fields: Record<string, string> = {}) {
    super(message)
    this.fields = fields
  }
}

export function searchPlaces(text: string, signal: AbortSignal): Promise<Place[]> {
  return request(`/api/places/?q=${encodeURIComponent(text)}`, { signal })
}

export function planTrip(trip: TripRequest, signal: AbortSignal): Promise<TripPlan> {
  const place = ({ label, lat, lon }: Place) => ({ label, lat, lon })
  return request('/api/plan/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...trip,
      origin: place(trip.origin),
      destination: place(trip.destination),
    }),
    signal,
  })
}

async function request<T>(url: string, options: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, options)
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError('Cannot reach the server. Check your connection and try again.')
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(
      body?.message ?? 'Something went wrong on the server. Please try again.',
      body?.fields,
    )
  }
  return body as T
}
