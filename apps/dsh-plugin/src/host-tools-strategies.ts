import { validStrategyDataset, validStrategyRef } from '@bybit-quant/quant-api-client'
import type { StrategyRef } from '@bybit-quant/quant-api-client'
import type { HostRuntime, ToolSpec } from './host-runtime.js'
import { object } from './lib/bybit-read-schema.js'
import {
  abstentionReasons,
  replayReferenceFields,
  researchToolOutput,
  selectedReasons,
  selectionOutput,
  strategyDatasetField,
} from './lib/strategy-tool-schema.js'

const invalid = { ok: false, code: 'invalid_arguments' } as const
const invalidResponse = { ok: false, code: 'invalid_response' } as const
const marketSymbol = /^[A-Z0-9]{1,24}USDT$/
const evidenceReference = /^sha256:[0-9a-f]{64}$/

function reference(args: Record<string, unknown>): StrategyRef | null {
  if (typeof args.strategy_id !== 'string' || typeof args.version !== 'string') return null
  const ref = { strategy_id: args.strategy_id, version: args.version }
  return validStrategyRef(ref) ? ref : null
}

function dataset(args: Record<string, unknown>): string | null {
  const version = args.dataset_version
  return typeof version === 'string' && validStrategyDataset(version) ? version : null
}

function references(value: unknown): StrategyRef[] | null {
  if (!Array.isArray(value) || value.length < 2 || value.length > 4) return null
  const refs: StrategyRef[] = []
  for (const item of value as unknown[]) {
    if (item === null || typeof item !== 'object' || Array.isArray(item)) return null
    const row = item as Record<string, unknown>
    if (Object.keys(row).length !== 2 || !Object.keys(row).every((key) => Object.hasOwn(replayReferenceFields, key)))
      return null
    const ref = reference(row)
    if (ref === null || refs.some((other) => other.strategy_id === ref.strategy_id && other.version === ref.version))
      return null
    refs.push(ref)
  }
  return refs
}

function requestOptions(signal?: AbortSignal) {
  return signal === undefined ? {} : { signal }
}

export function registerStrategyTools({ ctx, tool, engine, client, testnet }: HostRuntime): void {
  const research = engine.strategies
  const scope = { dataset_version: strategyDatasetField, ...replayReferenceFields }
  function register(
    name: string,
    description: string,
    properties: Record<string, unknown>,
    outputSchema: Record<string, unknown>,
    run: ToolSpec['run'],
  ) {
    ctx.tools.register(
      tool({
        name,
        description,
        parameters: object(properties),
        outputSchema,
        concurrent: true,
        async run(args, exec) {
          if (
            Object.keys(args).length !== Object.keys(properties).length ||
            !Object.keys(args).every((key) => Object.hasOwn(properties, key))
          )
            return invalid
          const result: unknown = await run(args, exec)
          if (result !== null && typeof result === 'object' && 'ok' in result && 'status' in result) {
            // Transport status is diagnostic metadata, not part of the model-facing result.
            const { status: _status, ...output } = result
            return output
          }
          return result
        },
      }),
    )
  }

  register(
    'quant_list_strategies',
    'List installed Python strategy versions and available local replay datasets.',
    {},
    researchToolOutput('StrategyCatalog'),
    (_args, { signal }) => research.catalog(requestOptions(signal)),
  )

  register(
    'quant_get_strategy_details',
    'Read authoritative metadata, settings and lifecycle status for an exact installed strategy version.',
    replayReferenceFields,
    researchToolOutput('StrategyDetail'),
    async (args, { signal }) => {
      const ref = reference(args)
      return ref === null ? invalid : research.detail(ref, requestOptions(signal))
    },
  )

  register(
    'quant_get_strategy_performance',
    'Read completed native replay metrics from this engine session for one exact strategy and archive.',
    scope,
    researchToolOutput('StrategyStudy'),
    async (args, { signal }) => {
      const version = dataset(args)
      const ref = reference(args)
      return version === null || ref === null ? invalid : research.performance(version, ref, requestOptions(signal))
    },
  )

  register(
    'quant_run_backtest',
    'Run an installed strategy version in the offline Nautilus replay using one compatible configured candle or market-event archive.',
    scope,
    researchToolOutput('StrategyStudy'),
    async (args, { signal }) => {
      const version = dataset(args)
      const ref = reference(args)
      return version === null || ref === null
        ? invalid
        : research.run({ dataset_version: version, strategies: [ref] }, requestOptions(signal))
    },
  )

  register(
    'quant_compare_strategies',
    'Compare two to four installed versions with the same archived data, costs and time windows.',
    {
      dataset_version: strategyDatasetField,
      strategies: {
        type: 'array',
        minItems: 2,
        maxItems: 4,
        uniqueItems: true,
        items: object(replayReferenceFields),
      },
    },
    researchToolOutput('StrategyStudy'),
    async (args, { signal }) => {
      const version = dataset(args)
      const refs = references(args.strategies)
      return version === null || refs === null
        ? invalid
        : research.run({ dataset_version: version, strategies: refs }, requestOptions(signal))
    },
  )

  register(
    'quant_select_strategy',
    'Read the protected native Testnet selection for one explicit USDT symbol. The result is advisory.',
    { symbol: { type: 'string', pattern: marketSymbol.source } },
    selectionOutput,
    async (args, { signal }) => {
      if (typeof args.symbol !== 'string' || !marketSymbol.test(args.symbol)) return invalid
      if (client.env !== 'testnet') return { ok: false, code: 'environment_mismatch' }
      const plan = await testnet.strategyPlan([args.symbol], signal)
      if (!plan.ok) return plan
      const selected = plan.data.choices[0]
      if (selected === undefined || selected.symbol !== args.symbol) return invalidResponse
      const { strategy_id: id, strategy_version: version, evaluation_ref: ref, reason } = selected
      const chosen = selectedReasons.find((value) => value === reason)
      const abstained = abstentionReasons.find((value) => value === reason)
      if (chosen !== undefined) {
        if (
          id === null ||
          version === null ||
          ref === null ||
          !validStrategyRef({ strategy_id: id, version }) ||
          !evidenceReference.test(ref)
        )
          return invalidResponse
      } else if (abstained === undefined || id !== null || version !== null || ref !== null) return invalidResponse
      return {
        ok: true,
        data: {
          symbol: selected.symbol,
          environment: 'testnet',
          advisory: true,
          asOfMs: plan.data.as_of_ms,
          windowEndMs: selected.window_end_ms,
          candleSha256: selected.candle_sha256,
          regime: selected.regime,
          outcome:
            chosen === 'highest_validated_score'
              ? 'selected'
              : chosen === 'cooldown_or_hysteresis'
                ? 'retained'
                : 'abstain',
          reason,
          strategyId: id,
          version,
          evaluationRef: ref,
        },
      }
    },
  )
}
