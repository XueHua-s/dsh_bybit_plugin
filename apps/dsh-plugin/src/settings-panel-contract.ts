import type { AiLoopEnvironment, AiLoopState } from './lib/ai-scheduler.js'
import type { AccountPermission, TestnetKeyDiagnostics } from './lib/bybit-read-account.js'
import type { Category } from './lib/bybit-types.js'

export const SETTINGS_PANEL_PATH = '/api/bybit-quant/settings'
export const SETTINGS_PERMISSION_CHECK_TIMEOUT_MS = 12_000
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
    mode:
      | 'native_testnet_requests'
      | 'native_mainnet_proposals'
      | 'mainnet_owner_unavailable'
      | 'simulated_decisions_only'
  }
}

export type PermissionCheck = { environment: SettingsEnvironment } & (
  | {
      status: 'verified'
      access: 'read_only' | 'read_write'
      permissions: AccountPermission[]
      testnet?: TestnetKeyDiagnostics
    }
  | { status: 'credentials_unavailable' | 'invalid_exchange_response' | 'unavailable' }
)
