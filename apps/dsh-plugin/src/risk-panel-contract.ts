import type { DemoOwnerStatus, NativeRiskObservation, PaperRiskObservation } from '@bybit-quant/quant-api-client'

export const RISK_PANEL_PATH = '/api/bybit-quant/risk'

export type RiskEnvironment = 'demo' | 'testnet' | 'mainnet' | 'internal_paper'
export type RiskDashboard = {
  environment: RiskEnvironment
  accountEnvironment: RiskEnvironment
  controlConfigured: boolean
  demoControl: {
    state: 'unconfigured' | 'unknown' | 'available'
    entry: NonNullable<DemoOwnerStatus['entry_control']> | null
  } | null
  native: NativeRiskObservation | PaperRiskObservation | null
  simulated: { maxPositionPct: number; maxDailyLossPct: number; maxDrawdownPct: number }
}
