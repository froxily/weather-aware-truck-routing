import { describe, expect, it } from 'vitest'

import type { Checkpoint } from '../src/api/types'
import { dayAndTime, duration, miles, nextFullHour, toInputValue } from '../src/lib/format'
import { clearestPoint, latToMercator, mercatorToLat, milesBetween, pointAtStep } from '../src/lib/geo'
import { causeText, legendLabels } from '../src/lib/risk'

describe('times', () => {
  const now = new Date('2026-12-28T05:20:00Z')

  it('shows a time on the clock of the place', () => {
    expect(dayAndTime(now, 'America/Denver')).toBe('Sun, Dec 27, 10:20 PM MST')
    expect(dayAndTime(now, 'America/New_York')).toBe('Mon, Dec 28, 12:20 AM EST')
  })

  it('fills the departure box in the time zone of the origin', () => {
    expect(toInputValue(now, 'America/Denver')).toBe('2026-12-27T22:20')
    expect(nextFullHour(now, 'America/Denver')).toBe('2026-12-27T23:00')
    expect(nextFullHour(now, 'Asia/Kolkata')).toBe('2026-12-28T11:00')
  })
})

it('writes durations and distances', () => {
  expect([45, 60, 1444].map(duration)).toEqual(['45 min', '1 h', '24 h 4 min'])
  expect([0, 0.4, 25.2, 2794.2].map(miles)).toEqual(['0 mi', '0.4 mi', '25 mi', '2,794 mi'])
})

describe('map positions', () => {
  it('moves the truck between track points and stops at the end', () => {
    const track: [number, number][] = [[0, 0], [2, 4]]
    expect(pointAtStep(track, 0.5)).toEqual([1, 2])
    expect(pointAtStep(track, 9)).toEqual([2, 4])
  })

  it('turns latitude into a map position and back', () => {
    expect(mercatorToLat(latToMercator(41.5))).toBeCloseTo(41.5)
  })

  it('measures miles', () => {
    expect(milesBetween([-100, 40], [-100, 41])).toBeCloseTo(69)
  })

  it('puts a route label where the other routes are far away', () => {
    const bent: [number, number][] = [[0, 0], [1, 2], [2, 0]]
    expect(clearestPoint(bent, [[[0, 0], [1, 0], [2, 0]]])).toEqual([1, 2])
  })
})

describe('risk text', () => {
  const checkpoint = (causes: string[], raised_by_load = false) =>
    ({ causes, raised_by_load }) as Checkpoint

  it('names the cause, and the load rule when it applied', () => {
    expect(causeText(checkpoint([]))).toBe('')
    expect(causeText(checkpoint(['wind', 'rain']))).toBe('Wind and rain')
    expect(causeText(checkpoint(['wind'], true))).toBe('Wind, raised by the load weight')
  })

  it('labels the legend with the thresholds from the server', () => {
    const rules = { wind: [25, 35, 45, 55], rain: [0.1, 0.25, 0.5, 1], snow: [] } as never
    expect(legendLabels('wind', rules)).toEqual(['under 25', '25', '35', '45', '55+'])
    expect(legendLabels('rain', rules)).toEqual(['under 0.1', '0.1', '0.25', '0.5', 'over 1'])
  })
})
