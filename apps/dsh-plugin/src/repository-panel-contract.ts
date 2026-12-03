import type { readRepositoryReference } from './lib/repository-reference.js'

export const REPOSITORY_PANEL_PATH = '/api/bybit-quant/research-reference'
export const REPOSITORY_READ_HEADER = 'x-bybit-quant-repository-read'
export const REPOSITORY_PANEL_TIMEOUT_MS = 12_000
export type RepositoryPanelSelector = { repository: string; revision?: string; path?: string }
export type RepositoryReceipt = Awaited<ReturnType<typeof readRepositoryReference>>
export type RepositoryPanelResponse =
  | { ok: true; environment: 'testnet'; receipt: RepositoryReceipt }
  | { ok: false; code: 'disabled' | 'ai_disabled' | 'invalid_arguments' | 'forbidden' | 'busy' | 'unavailable' }
