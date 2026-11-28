import { researchSchema } from '@bybit-quant/quant-api-client'
import type { HostRuntime } from './host-runtime.js'
import { object } from './lib/bybit-read-schema.js'

const marketScope = {
  source: { type: 'string', const: 'quant-engine' },
  environment: { type: 'string', const: 'testnet' },
  category: { type: 'string', const: 'linear' },
  executionReady: { type: 'boolean', const: false },
}

function marketOutputSchema(schema: 'RecentTradesResponse' | 'VenueEvidenceResponse' | 'InstrumentMetadataResponse') {
  const scope =
    schema === 'InstrumentMetadataResponse'
      ? { ...marketScope, category: { type: 'string', enum: ['linear', 'spot'] } }
      : marketScope
  const failure = { ok: { type: 'boolean', const: false }, code: { type: 'string' } }
  return {
    oneOf: [
      object({
        ...scope,
        ok: { type: 'boolean', const: true },
        status: { type: 'integer', const: 200 },
        data: researchSchema(schema),
      }),
      object({ ...scope, ...failure, status: { type: 'integer' } }, [...Object.keys(scope), 'ok', 'code']),
      object({ ok: failure.ok, code: { type: 'string', const: 'invalid_arguments' } }),
    ],
  }
}

/** Read-only service tools remain separate from account, candles and execution. */
export function registerTools(runtime: HostRuntime): void {
  const { ctx, tool, engine, testnet, settings } = runtime
  if (testnet.proposalConfigured && settings.env === 'testnet' && settings.aiBackgroundEnvironment === 'testnet') {
    registerStrategySubmission(runtime)
  }
  ctx.tools.register(
    tool({
      name: 'quant_get_testnet_strategy_receipt',
      description:
        'Read a durable Testnet strategy request by its original request ID. For a reversal, the top-level command describes the close and reverse_entry describes the separate opening order.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        required: ['request_id'],
        properties: { request_id: { type: 'string', pattern: '^[A-Za-z0-9_.:-]{1,128}$' } },
      },
      concurrent: true,
      async run(args, exec) {
        if (Object.keys(args).length !== 1 || typeof args.request_id !== 'string')
          return { ok: false, code: 'invalid_arguments' }
        return testnet.strategyReceipt(args.request_id, exec.signal)
      },
    }),
  )
  ctx.tools.register(
    tool({
      name: 'quant_get_testnet_strategy_plan',
      description:
        'Compute an advisory Testnet target portfolio for selected symbols from the native worker roster. Use quant_get_testnet_observation to see its strategy_symbols. The engine selects reviewed strategies and sizes targets from its own evidence.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        required: ['symbols'],
        properties: {
          symbols: {
            type: 'array',
            minItems: 1,
            maxItems: 4,
            uniqueItems: true,
            items: { type: 'string', pattern: '^[A-Z0-9]{1,24}USDT$' },
          },
        },
      },
      concurrent: true,
      async run(args, exec) {
        const symbols: unknown = args.symbols
        if (
          Object.keys(args).length !== 1 ||
          !Array.isArray(symbols) ||
          !symbols.every((symbol: unknown): symbol is string => typeof symbol === 'string')
        ) {
          return { ok: false, code: 'invalid_arguments' }
        }
        return testnet.strategyPlan(symbols, exec.signal)
      },
    }),
  )
  ctx.tools.register(
    tool({
      name: 'quant_get_testnet_observation',
      description:
        'Read the configured native Testnet worker status, or an original durable Testnet order receipt by request ID.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        properties: { request_id: { type: 'string', pattern: '^[A-Za-z0-9_.:-]{1,128}$' } },
      },
      concurrent: true,
      async run(args, exec) {
        if (Object.keys(args).length === 0) return testnet.status(exec.signal)
        if (
          Object.keys(args).length !== 1 ||
          !Object.hasOwn(args, 'request_id') ||
          typeof args.request_id !== 'string'
        ) {
          return { ok: false, code: 'invalid_arguments' }
        }
        return testnet.command(args.request_id, exec.signal)
      },
    }),
  )
  ctx.tools.register(
    tool({
      name: 'quant_get_engine_status',
      description:
        'Read the independent public linear Testnet engine status. Market readiness does not imply account, reconciliation or execution readiness.',
      parameters: { type: 'object', additionalProperties: false, properties: {} },
      concurrent: true,
      async run(args, exec) {
        if (Object.keys(args).length !== 0) return { ok: false, code: 'invalid_arguments' }
        return engine.status(exec.signal)
      },
    }),
  )
  for (const [read, name, description] of [
    [
      'market',
      'quant_get_market_snapshot',
      'Read one configured public linear Testnet ticker from the independent engine. May be partial with null prices; no candles, account data, execution permission or REST fallback.',
    ],
    [
      'orderBook',
      'quant_get_market_orderbook',
      'Read up to 50 levels per side from the independent public linear Testnet engine. Prices and sizes are decimal strings. A missing, stale or resynchronizing book is unavailable.',
    ],
    [
      'liquidations',
      'quant_get_market_liquidations',
      'Read up to 60 recent public linear Testnet liquidations received since the current subscription was acknowledged. Includes liquidated position side, bankruptcy price and executed size. An empty observation contains no received events.',
    ],
    [
      'trades',
      'quant_get_market_trades',
      'Read up to 60 public Linear Testnet trades matched in the last minute on the current connection. Includes exact price and size, taker side, and the observation start and capacity flag.',
    ],
    [
      'venueEvidence',
      'quant_get_venue_strategy_evidence',
      'Read public Linear Testnet research signals and sampled inputs for funding basis, open interest, liquidations, book imbalance and volume profile. Missing or incomplete observations abstain.',
    ],
  ] as const) {
    ctx.tools.register(
      tool({
        name,
        description,
        parameters: {
          type: 'object',
          additionalProperties: false,
          required: ['symbol'],
          properties: { symbol: { type: 'string', pattern: '^[A-Z0-9]{2,32}$', minLength: 2, maxLength: 32 } },
        },
        concurrent: true,
        ...(read === 'trades' ? { outputSchema: marketOutputSchema('RecentTradesResponse') } : {}),
        ...(read === 'venueEvidence' ? { outputSchema: marketOutputSchema('VenueEvidenceResponse') } : {}),
        async run(args, exec) {
          if (
            Object.keys(args).some((key) => key !== 'symbol') ||
            typeof args.symbol !== 'string' ||
            !/^[A-Z0-9]{2,32}$/.test(args.symbol)
          ) {
            return { ok: false, code: 'invalid_arguments' }
          }
          return engine[read](args.symbol, exec.signal)
        },
      }),
    )
  }
  ctx.tools.register(
    tool({
      name: 'quant_get_instrument_metadata',
      description:
        'Read persisted public Testnet spot or USDT perpetual instrument rules for one configured symbol. Stale observations are labeled and have no execution authority.',
      parameters: object({
        symbol: { type: 'string', pattern: '^[A-Z0-9]{2,32}$' },
        category: { type: 'string', enum: ['linear', 'spot'] },
      }),
      outputSchema: marketOutputSchema('InstrumentMetadataResponse'),
      concurrent: true,
      async run(args, exec) {
        if (
          Object.keys(args).length !== 2 ||
          typeof args.symbol !== 'string' ||
          !/^[A-Z0-9]{2,32}$/u.test(args.symbol) ||
          (args.category !== 'linear' && args.category !== 'spot')
        )
          return { ok: false, code: 'invalid_arguments' }
        return engine.instrumentMetadata(args.symbol, args.category, exec.signal)
      },
    }),
  )
}

function registerStrategySubmission({ ctx, tool, testnet, aiScheduler }: HostRuntime): void {
  ctx.tools.register(
    tool({
      name: 'quant_request_testnet_strategy',
      description:
        'Request one entry from selected reviewed symbols during the current explicitly authorized Testnet background cycle. The native owner evaluates the plan and risk and records the result.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        required: ['symbols', 'cycleId'],
        properties: {
          cycleId: { type: 'string' },
          symbols: {
            type: 'array',
            minItems: 1,
            maxItems: 4,
            uniqueItems: true,
            items: { type: 'string', pattern: '^[A-Z0-9]{1,24}USDT$' },
          },
        },
      },
      async run(args, exec) {
        const symbols: unknown = args.symbols
        if (
          Object.keys(args).length !== 2 ||
          typeof args.cycleId !== 'string' ||
          !Array.isArray(symbols) ||
          symbols.length < 1 ||
          symbols.length > 4 ||
          new Set(symbols).size !== symbols.length ||
          !symbols.every(
            (symbol: unknown): symbol is string => typeof symbol === 'string' && /^[A-Z0-9]{1,24}USDT$/u.test(symbol),
          )
        ) {
          return { ok: false, code: 'invalid_arguments' }
        }
        const entryRevision = await aiScheduler.testnetEntryRevision(args.cycleId, exec.signal)
        if (entryRevision === null) return { ok: false, code: 'testnet_cycle_not_authorized' }
        const requestId = args.cycleId
        const reservation = aiScheduler.reserveDecisionReceipt(requestId, 'testnet_strategy')
        if (reservation?.kind === 'duplicate') return testnet.strategyReceipt(requestId, exec.signal)
        if (reservation?.kind !== 'reserved')
          return { ok: false, code: 'testnet_request_already_pending', request_id: requestId }
        const handle = reservation.receipt
        try {
          if (
            testnet.sessionId === undefined ||
            !handle.beginDispatch({ kind: 'testnet', requestId, sessionId: testnet.sessionId }, exec.signal)
          ) {
            return { ok: false, code: 'testnet_cycle_not_authorized' }
          }
          const result = await testnet.submitStrategy(
            { request_id: requestId, symbols, entry_revision: entryRevision },
            exec.signal,
          )
          if (result.ok) {
            handle.commit(
              requestId,
              result.data.outcome === 'refused' || result.data.outcome === 'risk_rejected' ? 'rejected' : 'queued',
            )
            return result
          }
          if (
            [
              'invalid_request',
              'forbidden',
              'authentication_required',
              'capability_unavailable',
              'conflict',
              'not_found',
            ].includes(result.code)
          ) {
            handle.commit(requestId, 'rejected')
            return result
          }
          const recovered = await testnet.strategyReceipt(requestId, exec.signal)
          if (recovered.ok) {
            handle.commit(
              requestId,
              recovered.data.outcome === 'refused' || recovered.data.outcome === 'risk_rejected'
                ? 'rejected'
                : 'queued',
            )
            return recovered
          }
          handle.commit(requestId, 'uncertain')
          return { ok: false, code: 'testnet_request_unconfirmed', request_id: requestId }
        } finally {
          handle.release()
        }
      },
    }),
  )
}
