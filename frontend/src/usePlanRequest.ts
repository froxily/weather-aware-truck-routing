import { useRef, useState } from 'react'

import { ApiError, planTrip } from './api/client'
import type { TripPlan, TripRequest } from './api/types'

/** Asks the server for a plan. A newer request replaces an older one that is still running. */
export function usePlanRequest() {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const current = useRef<AbortController>(null)

  /** Returns the plan, or null if it failed or was replaced by a newer request. */
  const request = async (trip: TripRequest): Promise<TripPlan | null> => {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    setLoading(true)
    setError(null)
    try {
      return await planTrip(trip, controller.signal)
    } catch (problem) {
      if (!controller.signal.aborted) {
        setError(problem instanceof ApiError ? problem : new ApiError('Something went wrong.'))
      }
      return null
    } finally {
      if (current.current === controller) setLoading(false)
    }
  }

  return { loading, error, request }
}
