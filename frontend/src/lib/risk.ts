import type { Checkpoint, Condition, LayerName, RiskLevel, TripPlan } from '../api/types'

export const RISK_LEVELS: { name: string; color: string }[] = [
  { name: 'Low', color: '#2f9e5b' },
  { name: 'Moderate', color: '#e8b400' },
  { name: 'High', color: '#e8720c' },
  { name: 'Severe', color: '#c81e2b' },
  { name: 'No Travel', color: '#5b1a6e' },
]

export const LAYERS: { id: LayerName; name: string; unit: string }[] = [
  { id: 'risk', name: 'Risk', unit: '' },
  { id: 'wind', name: 'Wind', unit: 'mph' },
  { id: 'rain', name: 'Rain', unit: 'in/hr' },
  { id: 'snow', name: 'Snow', unit: 'in/hr' },
]

export const riskName = (level: RiskLevel) => RISK_LEVELS[level].name

/** Why a checkpoint has its level, such as "Wind, raised by the load". */
export function causeText({ causes, raised_by_load }: Checkpoint): string {
  if (causes.length === 0) return ''
  const names = causes.join(' and ')
  const text = names[0].toUpperCase() + names.slice(1)
  return raised_by_load ? `${text}, raised by the load weight` : text
}

/** The numbers under each colour of the legend. */
export function legendLabels(layer: LayerName, rules: TripPlan['rules']): string[] {
  if (layer === 'risk') return RISK_LEVELS.map((level) => level.name)
  const starts = rules[layer as Condition]
  const noTravel = layer === 'wind' ? `${starts[3]}+` : `over ${starts[3]}`
  return [`under ${starts[0]}`, ...starts.slice(0, 3).map(String), noTravel]
}
