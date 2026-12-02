import {
  TESTNET_PERFORMANCE_DAY_MS,
  testnetPerformanceParams,
  validStrategyDataset,
  validStrategyRef,
  type StrategyStudy,
} from '@bybit-quant/quant-api-client'
import type { HostRuntime } from './host-runtime.js'
import { dashboardOriginAllowed } from './lib/dashboard-origin.js'
import {
  STRATEGY_CENTER_PATH,
  STRATEGY_REPLAY_PATH,
  type StrategyExecutionView,
  type StrategyIndex,
  type StrategyPerformanceView,
  type StrategySection,
  type StrategyVersionView,
} from './strategy-center-contract.js'

type Read<T> = { ok: true; data: T } | { ok: false; code: string }

function visible<T>(result: Read<T>): StrategySection<T> {
  if (result.ok) return { ok: true, data: result.data }
  const code =
    result.code === 'not_found'
      ? 'not_found'
      : result.code === 'testnet_observation_disabled'
        ? 'disabled'
        : result.code === 'conflict'
          ? 'conflict'
          : 'unavailable'
  return { ok: false, code }
}

function strategyScope(query: URLSearchParams) {
  if (
    [...query.keys()].some(
      (key) => !['strategy_id', 'version', 'dataset_version'].includes(key) || query.getAll(key).length !== 1,
    )
  )
    return null
  const strategy = { strategy_id: query.get('strategy_id') ?? '', version: query.get('version') ?? '' }
  const dataset = query.get('dataset_version')
  return validStrategyRef(strategy) && (dataset === null || validStrategyDataset(dataset))
    ? { strategy, dataset }
    : null
}

function replayScope(query: URLSearchParams) {
  const compareId = query.get('compare_id')
  const compareVersion = query.get('compare_version')
  const primary = new URLSearchParams(query)
  primary.delete('compare_id')
  primary.delete('compare_version')
  const scope = strategyScope(primary)
  if (scope === null || scope.dataset === null) return null
  if (compareId === null && compareVersion === null)
    return { dataset_version: scope.dataset, strategies: [scope.strategy] }
  if (
    compareId === null ||
    compareVersion === null ||
    query.getAll('compare_id').length !== 1 ||
    query.getAll('compare_version').length !== 1
  )
    return null
  const comparison = { strategy_id: compareId, version: compareVersion }
  if (
    !validStrategyRef(comparison) ||
    (comparison.strategy_id === scope.strategy.strategy_id && comparison.version === scope.strategy.version)
  )
    return null
  return { dataset_version: scope.dataset, strategies: [scope.strategy, comparison] }
}

export function registerStrategyCenter({ ctx, engine, settings, testnet }: HostRuntime): void {
  const json = (
    data:
      | StrategyIndex
      | StrategyVersionView
      | StrategyExecutionView
      | StrategyPerformanceView
      | StrategySection<StrategyStudy>
      | { code: 'invalid_arguments' },
    status = 200,
  ) => Response.json(data, { status, headers: { 'cache-control': 'no-store' } })

  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(
      () =>
        web.connection.fetch.register({
          path: STRATEGY_CENTER_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          async fetch(request) {
            const { signal } = request
            const query = new URL(request.url).searchParams
            const execution = query.get('execution_request')
            if (execution !== null) {
              if (query.size !== 1 || !/^[A-Za-z0-9_.:-]{1,128}$/u.test(execution))
                return json({ code: 'invalid_arguments' }, 422)
              const evidence =
                settings.env === 'testnet'
                  ? visible(await testnet.strategyExecution(execution, signal))
                  : ({ ok: false, code: 'disabled' } as const)
              return json({ view: 'execution', request_id: execution, evidence })
            }
            const symbol = query.get('performance_symbol')
            if (symbol !== null) {
              const start = query.get('start_ms') ?? ''
              const end = query.get('end_ms') ?? ''
              const range = {
                symbol,
                start_ms: Number(start),
                end_ms: Number(end),
                opened_since_ms: Math.max(1, Number(start) - TESTNET_PERFORMANCE_DAY_MS),
              }
              if (
                query.size !== 3 ||
                !/^[0-9]{1,13}$/u.test(start) ||
                !/^[0-9]{1,13}$/u.test(end) ||
                testnetPerformanceParams(range) === null
              )
                return json({ code: 'invalid_arguments' }, 422)
              const performance =
                settings.env === 'testnet'
                  ? visible(await testnet.strategyPerformance(range, signal))
                  : ({ ok: false, code: 'disabled' } as const)
              return json({ view: 'performance', performance })
            }
            if (query.size === 0) {
              const disabled = { ok: false, code: 'testnet_observation_disabled' } as const
              const [catalog, candidates, native, activations] = await Promise.all([
                engine.strategies.catalog({ signal }),
                engine.researchLab.candidates({ signal }),
                settings.env === 'testnet' ? testnet.strategyHistory(signal) : disabled,
                settings.env === 'testnet' ? testnet.strategyActivations(signal) : disabled,
              ])
              return json({
                view: 'index',
                catalog: visible(catalog),
                candidates: visible(candidates),
                native: visible(native),
                activations: visible(activations),
              })
            }
            const scope = strategyScope(query)
            if (scope === null) return json({ code: 'invalid_arguments' }, 422)
            const { strategy, dataset } = scope
            const [detail, report] = await Promise.all([
              engine.strategies.detail(strategy, { signal }),
              dataset === null ? null : engine.strategies.performance(dataset, strategy, { signal }),
            ])
            return json({
              view: 'version',
              strategy,
              dataset,
              detail: visible(detail),
              report: report === null ? null : visible(report),
            })
          },
        }),
      'bybit-quant: strategy center dashboard',
    )
    web.effect(
      () =>
        web.connection.fetch.register({
          path: STRATEGY_REPLAY_PATH,
          methods: ['POST'],
          requestBody: 'buffered',
          async fetch(request) {
            const url = new URL(request.url)
            if (request.headers.get('x-bybit-quant-action') !== 'run-replay' || !dashboardOriginAllowed(request, url))
              return json({ code: 'invalid_arguments' }, 403)
            const scope = replayScope(url.searchParams)
            if (scope === null || request.body !== null) return json({ code: 'invalid_arguments' }, 422)
            const result = await engine.strategies.run(scope, { signal: request.signal })
            return json(visible(result))
          },
        }),
      'bybit-quant: run strategy replay',
    )
  })
}
