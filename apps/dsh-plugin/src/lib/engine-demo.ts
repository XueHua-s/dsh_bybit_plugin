import {
  createDemoReadClient,
  createDemoControlClient,
  type DemoEntryAction,
  type VenueHistoryQuery,
} from '@bybit-quant/quant-api-client'
import { createLocalCapabilityProvider, localCapabilityScope } from './local-capability.js'

/** Bind Demo reads and its optional independent stop principal to one owner session. */
export function createDemoObserver(config: Record<string, unknown>) {
  const configured = ['demoObservationSocket', 'demoSessionId', 'demoStatusBaseUrl'].some(
    (key) => config[key] !== undefined,
  )
  const scope = configured
    ? localCapabilityScope(
        config.demoObservationSocket,
        config.demoStatusBaseUrl ?? 'http://127.0.0.1:8769',
        config.demoSessionId,
        'demo',
      )
    : undefined
  const provider = scope === undefined ? undefined : createLocalCapabilityProvider(scope)
  const client =
    scope === undefined || provider === undefined
      ? undefined
      : createDemoReadClient({ baseUrl: scope.origin, sessionId: scope.sessionId, serviceCapability: provider.resolve })
  const disabled = { ok: false, code: 'demo_observation_disabled' } as const
  const controlScope =
    config.demoEntryControlSocket === undefined
      ? undefined
      : localCapabilityScope(config.demoEntryControlSocket, scope?.origin, scope?.sessionId, 'demo')
  if (controlScope !== undefined && controlScope.socketPath === scope?.socketPath) throw new Error('invalid_config')
  const controlProvider = controlScope === undefined ? undefined : createLocalCapabilityProvider(controlScope)
  const control =
    controlScope === undefined || controlProvider === undefined
      ? undefined
      : createDemoControlClient({
          baseUrl: controlScope.origin,
          sessionId: controlScope.sessionId,
          serviceCapability: controlProvider.resolve,
        })
  const controlDisabled = { ok: false, code: 'demo_control_disabled' } as const

  return {
    configured,
    sessionId: scope?.sessionId,
    controlConfigured: control !== undefined,
    changeEntry(action: DemoEntryAction, requestId: string, signal?: AbortSignal) {
      return (
        control?.changeEntry(action, requestId, signal === undefined ? {} : { signal }) ??
        Promise.resolve(controlDisabled)
      )
    },
    status(signal?: AbortSignal) {
      return client?.status(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    book(signal?: AbortSignal) {
      return client?.book(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    risk(signal?: AbortSignal) {
      return client?.risk(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    venueHistory(query: VenueHistoryQuery, signal: AbortSignal) {
      return client?.venueHistory(query, { signal }) ?? Promise.resolve(disabled)
    },
    command(requestId: string, signal?: AbortSignal) {
      return client?.command(requestId, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    cancellation(requestId: string, signal?: AbortSignal) {
      return client?.cancellation(requestId, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    close() {
      client?.close()
      provider?.close()
      control?.close()
      controlProvider?.close()
    },
  }
}
