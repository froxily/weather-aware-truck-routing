import { describe, expect, it } from 'vitest'

import type { LonLat } from '../src/api/types'
import { RISK_LEVELS } from '../src/lib/risk'
import { closestSites, corridorOpacity, pixelGrid, RAMP, shareOfNextHour, traceCorridor } from '../src/map/heatmap'

const ROAD: LonLat[] = [[-100, 40], [-96, 40]]

describe('closestSites', () => {
  const sites: [number, number][] = Array.from({ length: 12 }, (_, i) => [i * 10, 0])

  it('gives weights that add up to 1', () => {
    const total = closestSites([33, 5], sites).reduce((sum, [, weight]) => sum + weight, 0)
    expect(total).toBeCloseTo(1)
  })

  it('counts the closest site the most', () => {
    const [[site, weight], [, next]] = closestSites([31, 0], sites)
    expect(site).toBe(3)
    expect(weight).toBeGreaterThan(next)
  })

  it('shows the exact forecast on top of a site', () => {
    const [[site, weight]] = closestSites([50, 0], sites)
    expect(site).toBe(5)
    expect(weight).toBeCloseTo(1, 3)
  })

  it('works with a single site', () => {
    expect(closestSites([5, 5], [[0, 0]])).toEqual([[0, 1]])
  })
})

describe('corridor', () => {
  const grid = pixelGrid([ROAD], 20)
  const corridor = traceCorridor(grid, [ROAD], 20)
  const shareAt = (point: LonLat) => {
    const [x, y] = grid.toPixel(point)
    return corridor[Math.floor(y) * grid.width + Math.floor(x)]
  }

  it('covers a long straight road between its two points', () => {
    for (const lon of [-99.5, -98, -96.5]) expect(shareAt([lon, 40])).toBeLessThan(0.15)
  })

  it('measures the distance to the road in miles', () => {
    expect(shareAt([-98, 40 + 10 / 69])).toBeCloseTo(0.5, 1)
  })

  it('is empty outside the corridor and fades towards its edge', () => {
    expect(shareAt([-98, 40 + 20.6 / 69])).toBeGreaterThan(1)
    expect(corridorOpacity(0)).toBe(1)
    expect(corridorOpacity(1)).toBe(0)
    expect(corridorOpacity(0.85)).toBeCloseTo(0.5)
  })
})

it('shows rain and snow for the hour in progress, like the checkpoints do', () => {
  expect(shareOfNextHour(0, 'snow')).toBe(0)
  expect(shareOfNextHour(0.25, 'snow')).toBe(1)
  expect(shareOfNextHour(0.75, 'risk')).toBe(1)
  expect(shareOfNextHour(0.25, 'wind')).toBe(0.25)
})

it('changes colour exactly where the risk level changes', () => {
  const colorAt = (score: number) => {
    const start = Math.floor(score * 50) * 4
    return '#' + [...RAMP.slice(start, start + 3)].map((c) => c.toString(16).padStart(2, '0')).join('')
  }
  RISK_LEVELS.forEach(({ color }, level) => {
    expect(colorAt(level)).toBe(color)
    expect(colorAt(level + 0.98)).toBe(color)
  })
})
