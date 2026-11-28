import { createMainnetControlClient, createMainnetReadClient } from '@bybit-quant/quant-api-client'
import type {
  MainnetObservation,
  MainnetOwnerStatus,
  MainnetTradingBook,
  VenueHistoryQuery,
} from '@bybit-quant/quant-api-client'
import { createLocalCapabilityProvider, localCapabilityScope } from './local-capability.js'

export function createMainnetObserver(config: Record<string, unknown>) {
  const configured = [
    'mainnetObservationSocket',
    'mainnetSessionId',
    'mainnetStatusBaseUrl',
    'mainnetControlSocket',
  ].some((key) => config[key] !== undefined)
  const scope = configured
    ? localCapabilityScope(
        config.mainnetObservationSocket,
        config.mainnetStatusBaseUrl ?? 'http://127.0.0.1:8768',
        config.mainnetSessionId,
        'mainnet',
      )
    : undefined
  const provider = scope === undefined ? undefined : createLocalCapabilityProvider(scope)
  const client =
    scope === undefined || provider === undefined
      ? undefined
      : createMainnetReadClient({
          baseUrl: scope.origin,
          sessionId: scope.sessionId,
          serviceCapability: provider.resolve,
        })
  const controlScope =
    scope === undefined || config.mainnetControlSocket === undefined
      ? undefined
      : localCapabilityScope(config.mainnetControlSocket, scope.origin, scope.sessionId, 'mainnet')
  if (controlScope !== undefined && controlScope.socketPath === scope?.socketPath) throw new Error('invalid_config')
  const controlProvider = controlScope === undefined ? undefined : createLocalCapabilityProvider(controlScope)
  const control =
    controlScope === undefined || controlProvider === undefined
      ? undefined
      : createMainnetControlClient({
          baseUrl: controlScope.origin,
          sessionId: controlScope.sessionId,
          serviceCapability: controlProvider.resolve,
        })
  const disabled = { ok: false, code: 'mainnet_observation_disabled' } as const

  return {
    control,
    sessionId: scope?.sessionId,
    book(signal?: AbortSignal): Promise<MainnetObservation<MainnetTradingBook> | typeof disabled> {
      return client?.book(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    risk(signal?: AbortSignal) {
      return client?.risk(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    venueHistory(query: VenueHistoryQuery, signal: AbortSignal) {
      return client?.venueHistory(query, { signal }) ?? Promise.resolve(disabled)
    },
    status(signal?: AbortSignal): Promise<MainnetObservation<MainnetOwnerStatus> | typeof disabled> {
      return client?.status(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    close() {
      client?.close()
      provider?.close()
      control?.close()
      controlProvider?.close()
    },
  }
}
