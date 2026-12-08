import type { components } from './generated/testnet-paths.js'

export type NativeRiskObservation = components['schemas']['NativeRiskObservation']

export function validRiskClock(data: NativeRiskObservation): boolean {
  const { valuation_time_ms: valuedAt, capture_time_ms: capturedAt } = data
  return (
    (valuedAt === null
      ? !data.reconciliation_complete && data.exposure === null && data.protected
      : data.reconciliation_complete && valuedAt <= capturedAt && capturedAt - valuedAt <= 30_000) &&
    data.events.every(
      (event, index) =>
        event.at_ms <= capturedAt + 1000 && (index === 0 || event.at_ms <= data.events[index - 1]!.at_ms),
    )
  )
}
