import { createMainnetControlClient, createMainnetReadClient } from '@bybit-quant/quant-api-client'
import type {
  MainnetObservation,
  MainnetOwnerStatus,
  MainnetStrategyRequest,
  MainnetTradingBook,
  VenueHistoryQuery,
} from '@bybit-quant/quant-api-client'
import { createLocalCapabilityProvider, localCapabilityScope } from './local-capability.js'

export function createMainnetObserver(config: Record<string, unknown>) {
  const configured = ['mainnetObservationSocket', 'mainnetSessionId', 'mainnetStatusBaseUrl'].some(
    (key) => config[key] !== undefined,
  )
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
  const proposalScope =
    scope === undefined || config.mainnetProposalSocket === undefined
      ? undefined
      : localCapabilityScope(config.mainnetProposalSocket, scope.origin, scope.sessionId, 'mainnet')
  const paths = [scope?.socketPath, controlScope?.socketPath, proposalScope?.socketPath].filter(
    (path): path is string => path !== undefined,
  )
  if (new Set(paths).size !== paths.length) throw new Error('invalid_config')
  const proposalProvider = proposalScope === undefined ? undefined : createLocalCapabilityProvider(proposalScope)
  const control =
    scope === undefined || (controlProvider === undefined && proposalProvider === undefined)
      ? undefined
      : createMainnetControlClient({
          baseUrl: scope.origin,
          sessionId: scope.sessionId,
          ...(controlProvider === undefined ? {} : { serviceCapability: controlProvider.resolve }),
          ...(proposalProvider === undefined ? {} : { proposalCapability: proposalProvider.resolve }),
        })
  const disabled = { ok: false, code: 'mainnet_observation_disabled' } as const

  return {
    control,
    configured: client !== undefined,
    proposalConfigured: control !== undefined && proposalProvider !== undefined,
    strategyPlan(signal?: AbortSignal) {
      return control?.strategyPlan(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    strategyRequest(input: MainnetStrategyRequest, signal?: AbortSignal) {
      return control?.strategyRequest(input, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    strategyReceipt(requestId: string, signal?: AbortSignal) {
      return control?.strategyReceipt(requestId, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    async reconcileStrategyDispatch(requestId: string, signal: AbortSignal): Promise<boolean> {
      if (control === undefined) return false
      const result = await control.strategyReceipt(requestId, { signal })
      if (!result.ok) {
        // The owner must fence a delayed POST before absence can settle a checkpoint.
        return result.code === 'not_found' && (await control.abandonMissingStrategy(requestId, { signal })).ok
      }
      const { leg, outcome } = result.data
      if (leg.command_id === null && leg.command_state === null) {
        return outcome === 'refused' || outcome === 'risk_rejected'
      }
      return (
        leg.command_id !== null &&
        leg.command_state !== null &&
        ['filled', 'cancelled', 'rejected', 'risk_rejected'].includes(leg.command_state)
      )
    },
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
    status(
      signal?: AbortSignal,
      includeStrategyActivity = false,
    ): Promise<MainnetObservation<MainnetOwnerStatus> | typeof disabled> {
      return (
        client?.status({ includeStrategyActivity, ...(signal === undefined ? {} : { signal }) }) ??
        Promise.resolve(disabled)
      )
    },
    close() {
      client?.close()
      provider?.close()
      controlProvider?.close()
      control?.close()
      proposalProvider?.close()
    },
  }
}
