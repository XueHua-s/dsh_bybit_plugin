import type { AiLoopEnvironment, AiLoopState } from './lib/ai-scheduler.js'
import type { AccountPermission } from './lib/bybit-read-account.js'
import type { Category } from './lib/bybit-types.js'

export const SETTINGS_PANEL_PATH = '/api/bybit-quant/settings'
export type SettingsEnvironment = 'testnet' | 'demo' | 'live'

export type DashboardSettings = {
  environment: SettingsEnvironment
  symbol: string
  category: Category
  watchlist: string[]
  timeframes: string[]
  backtestFeeBps: number
  risk: {
    previewNotionalUsdt: number
    aiEnabled: boolean
    maxPositionPct: number
    maxOpenPositions: number
    riskPerTradePct: number
    maxDailyLossPct: number
    maxDrawdownPct: number
  }
  automation: {
    state: AiLoopState
    enabled: boolean
    intervalMs: number
    environment: AiLoopEnvironment
    mode: 'native_testnet_requests' | 'simulated_decisions_only'
  }
}

export type PermissionCheck = { environment: SettingsEnvironment } & (
  | { status: 'verified'; access: 'read_only' | 'read_write'; permissions: AccountPermission[] }
  | { status: 'credentials_unavailable' | 'invalid_exchange_response' | 'unavailable' }
)
