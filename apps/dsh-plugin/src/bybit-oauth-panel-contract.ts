import type { DshConnectAction, DshOAuthAttempt, DshOAuthStatus } from '@bybit-quant/quant-api-client'

export const BYBIT_OAUTH_PANEL_PATH = '/api/bybit-quant/oauth'
export const BYBIT_OAUTH_ACTION_PATH = `${BYBIT_OAUTH_PANEL_PATH}/actions`
export const BYBIT_CONNECT_PATH = '/api/v1/bybit/connect'
export const BYBIT_OAUTH_ACTION_HEADER = 'x-bybit-quant-oauth'
export const BYBIT_OWNER_LINK_CODE = /^[a-z0-9_]{6,16}\.[a-f0-9]{48}$/u

type Step<T> = T extends { attempt: string } ? Omit<T, 'attempt'> : never
export type BybitAuthorizationStatus = DshOAuthStatus
export type BybitAuthorizationAttempt = DshOAuthAttempt
export type BybitAuthorizationStep = Step<BybitAuthorizationAttempt>
export type BybitAuthorizationAction = DshConnectAction | { action: 'link_owner'; code: string }
