import type { NativeRiskObservation, PaperRiskObservation } from '@bybit-quant/quant-api-client'

export const RISK_PANEL_PATH = '/api/bybit-quant/risk'

export type RiskEnvironment = 'testnet' | 'mainnet' | 'internal_paper'
export type RiskDashboard = {
  environment: RiskEnvironment
  controlConfigured: boolean
  native: NativeRiskObservation | PaperRiskObservation | null
  simulated: { maxPositionPct: number; maxDailyLossPct: number; maxDrawdownPct: number }
}
