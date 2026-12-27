import type { Checkpoint } from '../api/types'
import { dayAndTime } from '../lib/format'
import { causeText } from '../lib/risk'
import { RiskChip } from './RiskChip'

export function CheckpointDetails({ routeId, checkpoint }: { routeId: string; checkpoint: Checkpoint }) {
  const cause = causeText(checkpoint)
  return (
    <div className="checkpoint-details">
      <p className="checkpoint-title">
        Route {routeId}, mile {Math.round(checkpoint.mile)}
      </p>
      <p>Arrive {dayAndTime(checkpoint.arrival, checkpoint.timezone)}</p>
      <p className="checkpoint-risk">
        <RiskChip level={checkpoint.level} />
        {cause && <span>{cause}</span>}
      </p>
      <dl>
        <dt>Wind</dt>
        <dd>
          {checkpoint.wind_mph} mph <small>gusts {checkpoint.gust_mph}</small>
        </dd>
        <dt>Rain</dt>
        <dd>{checkpoint.rain_in_hr} in/hr</dd>
        <dt>Snow</dt>
        <dd>{checkpoint.snow_in_hr} in/hr</dd>
      </dl>
    </div>
  )
}
