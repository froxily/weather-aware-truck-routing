import type { LonLat } from '../api/types'

const MILES_PER_DEGREE = 69
const RADIANS = Math.PI / 180

/** Flat-map distance in miles. Good to about 1% over the short distances used here. */
export function milesBetween(a: LonLat, b: LonLat): number {
  const east = (b[0] - a[0]) * Math.cos(((a[1] + b[1]) / 2) * RADIANS)
  return Math.hypot(east, b[1] - a[1]) * MILES_PER_DEGREE
}

export function boundsOf(points: LonLat[]): [west: number, south: number, east: number, north: number] {
  let [west, south, east, north] = [Infinity, Infinity, -Infinity, -Infinity]
  for (const [lon, lat] of points) {
    west = Math.min(west, lon)
    south = Math.min(south, lat)
    east = Math.max(east, lon)
    north = Math.max(north, lat)
  }
  return [west, south, east, north]
}

/** Vertical position on a web map, where rows of pixels are not evenly spaced in latitude. */
export const latToMercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * RADIANS) / 2))

export const mercatorToLat = (y: number) => (2 * Math.atan(Math.exp(y)) - Math.PI / 2) / RADIANS

/** The point between two steps of a list, for example a truck position at step 3.4. */
export function pointAtStep(points: LonLat[], step: number): LonLat {
  const before = Math.min(Math.max(Math.floor(step), 0), points.length - 1)
  const after = Math.min(before + 1, points.length - 1)
  const share = Math.min(Math.max(step - before, 0), 1)
  const [a, b] = [points[before], points[after]]
  return [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share]
}

/** The point of a line that is farthest from all the other lines: a clear spot for its label. */
export function clearestPoint(line: LonLat[], others: LonLat[][]): LonLat {
  const crowd = others.flat()
  let best = line[Math.floor(line.length / 2)]
  let bestGap = -1
  for (const point of line) {
    let gap = Infinity
    for (const other of crowd) gap = Math.min(gap, milesBetween(point, other))
    if (gap > bestGap && gap !== Infinity) [best, bestGap] = [point, gap]
  }
  return best
}
