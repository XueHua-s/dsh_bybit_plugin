import { randomUUID } from 'node:crypto'
import {
  createTestnetReadClient,
  type TestnetEntryAction,
  type TestnetEntryResult,
  type TestnetPerformanceQuery,
  type TestnetStrategyRequest,
  type TestnetResult,
  type TradingBook,
  type VenueHistoryQuery,
} from '@bybit-quant/quant-api-client'
import { createLocalCapabilityProvider, localCapabilityScope } from './local-capability.js'

/** Keep the Testnet observation capability on the Host and separate from paper control. */
export function createTestnetObserver(config: Record<string, unknown>) {
  const configured = ['testnetObservationSocket', 'testnetSessionId', 'testnetStatusBaseUrl'].some(
    (key) => config[key] !== undefined,
  )
  const scope = configured
    ? localCapabilityScope(
        config.testnetObservationSocket,
        config.testnetStatusBaseUrl ?? 'http://127.0.0.1:8767',
        config.testnetSessionId,
        'testnet',
      )
    : undefined
  const provider = scope === undefined ? undefined : createLocalCapabilityProvider(scope)
  const proposalScope =
    config.testnetProposalSocket === undefined
      ? undefined
      : localCapabilityScope(config.testnetProposalSocket, scope?.origin, scope?.sessionId, 'testnet')
  const controlScope =
    config.testnetControlSocket === undefined
      ? undefined
      : localCapabilityScope(config.testnetControlSocket, scope?.origin, scope?.sessionId, 'testnet')
  const paths = [scope, proposalScope, controlScope].flatMap((value) => (value === undefined ? [] : [value.socketPath]))
  if (new Set(paths).size !== paths.length) throw new Error('invalid_config')
  const proposal = proposalScope === undefined ? undefined : createLocalCapabilityProvider(proposalScope)
  const control = controlScope === undefined ? undefined : createLocalCapabilityProvider(controlScope)
  const client =
    scope !== undefined && provider !== undefined
      ? createTestnetReadClient({
          baseUrl: scope.origin,
          sessionId: scope.sessionId,
          serviceCapability: provider.resolve,
          ...(proposal === undefined ? {} : { proposalCapability: proposal.resolve }),
          ...(control === undefined ? {} : { controlCapability: control.resolve }),
        })
      : undefined
  const disabled = { ok: false, code: 'testnet_observation_disabled' } as const
  const controlDisabled = { ok: false, code: 'testnet_control_disabled' } as const

  return {
    configured,
    sessionId: scope?.sessionId,
    proposalConfigured: proposal !== undefined,
    controlConfigured: control !== undefined,
    changeEntry(
      action: TestnetEntryAction,
      signal?: AbortSignal,
    ): Promise<TestnetEntryResult | typeof controlDisabled> {
      if (control === undefined || client === undefined) return Promise.resolve(controlDisabled)
      return client.changeEntry(action, randomUUID(), signal === undefined ? {} : { signal })
    },
    book(signal?: AbortSignal): Promise<TestnetResult<TradingBook> | typeof disabled> {
      return client?.book(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    risk(signal?: AbortSignal) {
      return client?.risk(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    venueHistory(query: VenueHistoryQuery, signal: AbortSignal) {
      return client?.venueHistory(query, { signal }) ?? Promise.resolve(disabled)
    },
    status(signal?: AbortSignal) {
      return client?.status(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    command(requestId: string, signal?: AbortSignal) {
      return client?.command(requestId, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    strategyPlan(symbols: readonly string[], signal?: AbortSignal) {
      return client?.strategyPlan(symbols, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    async selectStrategies(symbols: readonly string[], signal?: AbortSignal) {
      if (client === undefined) return disabled
      const options = signal === undefined ? {} : { signal }
      const result = await client.selectStrategies(symbols, options)
      return !result.ok && result.code === 'not_found' ? client.strategyPlan(symbols, options) : result
    },
    strategyReceipt(requestId: string, signal?: AbortSignal) {
      return client?.strategyReceipt(requestId, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    strategyHistory(signal?: AbortSignal) {
      return client?.strategyHistory(signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    strategyExecution(requestId: string, signal: AbortSignal) {
      return client?.strategyExecution(requestId, { signal }) ?? Promise.resolve(disabled)
    },
    strategyPerformance(query: TestnetPerformanceQuery, signal: AbortSignal) {
      return client?.strategyPerformance(query, { signal }) ?? Promise.resolve(disabled)
    },
    strategyActivations(signal: AbortSignal) {
      return client?.activations({ signal }) ?? Promise.resolve(disabled)
    },
    submitStrategy(input: TestnetStrategyRequest, signal?: AbortSignal) {
      return client?.submitStrategy(input, signal === undefined ? {} : { signal }) ?? Promise.resolve(disabled)
    },
    async entryGate(signal?: AbortSignal) {
      const result = await client?.status(signal === undefined ? {} : { signal })
      return result?.ok
        ? {
            allowed:
              result.data.scheduling_allowed && (proposal === undefined || result.data.strategy_grant_active === true),
            revision: result.data.entry_revision,
          }
        : { allowed: false, revision: 0 }
    },
    close() {
      client?.close()
      provider?.close()
      proposal?.close()
      control?.close()
    },
  }
}
