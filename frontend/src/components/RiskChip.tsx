import type { RiskLevel } from '../api/types'
import { RISK_LEVELS } from '../lib/risk'

/** A risk level is always written out, never shown by colour alone. */
export function RiskChip({ level }: { level: RiskLevel }) {
  const { name, color } = RISK_LEVELS[level]
  return (
    <span className="risk-chip">
      <i style={{ background: color }} />
      {name}
    </span>
  )
}
