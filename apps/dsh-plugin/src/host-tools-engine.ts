import type { HostRuntime } from './host-runtime.js'
import { object } from './lib/bybit-read-schema.js'
import { engineToolOutput, mainnetToolOutput, testnetToolOutput } from './lib/native-tool-output-schema.js'

/** Read-only service tools remain separate from account, candles and execution. */
export function registerTools(runtime: HostRuntime): void {
  const { ctx, tool, engine, testnet, mainnet, settings } = runtime
  if (mainnet.proposalConfigured && settings.env === 'live' && settings.aiBackgroundEnvironment === 'live') {
    registerMainnetStrategyTools(runtime)
  }
  if (testnet.proposalConfigured && settings.env === 'testnet' && settings.aiBackgroundEnvironment === 'testnet') {
    registerStrategySubmission(runtime)
  }
  ctx.tools.register(
    tool({
      name: 'quant_get_testnet_strategy_receipt',
      outputSchema: testnetToolOutput('receipt'),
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
      outputSchema: testnetToolOutput('plan'),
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
      outputSchema: testnetToolOutput('observation'),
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
      outputSchema: engineToolOutput('HealthResponse'),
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
        outputSchema: engineToolOutput(
          (
            {
              market: 'MarketResponse',
              orderBook: 'OrderBookResponse',
              liquidations: 'LiquidationsResponse',
              trades: 'RecentTradesResponse',
              venueEvidence: 'VenueEvidenceResponse',
            } as const
          )[read],
        ),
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
      outputSchema: engineToolOutput('InstrumentMetadataResponse'),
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

function registerMainnetStrategyTools({ ctx, tool, mainnet, aiScheduler }: HostRuntime): void {
  ctx.tools.register(
    tool({
      name: 'quant_get_mainnet_strategy_plan',
      description: 'Read the immutable reviewed Mainnet strategy roster and current generation.',
      parameters: { type: 'object', additionalProperties: false, properties: {} },
      outputSchema: mainnetToolOutput('plan'),
      concurrent: true,
      async run(args, exec) {
        return Object.keys(args).length === 0
          ? mainnet.strategyPlan(exec.signal)
          : { ok: false, code: 'invalid_arguments' }
      },
    }),
  )
  ctx.tools.register(
    tool({
      name: 'quant_get_mainnet_strategy_receipt',
      description: 'Read an existing Mainnet proposal receipt by its original cycle request ID.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        required: ['request_id'],
        properties: { request_id: { type: 'string', pattern: '^[A-Za-z0-9_.:-]{1,128}$' } },
      },
      outputSchema: mainnetToolOutput('receipt'),
      concurrent: true,
      async run(args, exec) {
        return Object.keys(args).length === 1 && typeof args.request_id === 'string'
          ? mainnet.strategyReceipt(args.request_id, exec.signal)
          : { ok: false, code: 'invalid_arguments' }
      },
    }),
  )
  ctx.tools.register(
    tool({
      name: 'quant_request_mainnet_strategy',
      description: 'Submit one bounded target exposure proposal from the owner-reviewed Mainnet plan.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        required: [
          'cycle_id',
          'symbol',
          'strategy_id',
          'strategy_version',
          'grant_digest',
          'evidence_digest',
          'target_exposure',
          'generation',
          'reconciliation_revision',
        ],
        properties: {
          cycle_id: { type: 'string', pattern: '^[A-Za-z0-9_.:-]{1,128}$' },
          symbol: { type: 'string', pattern: '^[A-Z0-9]{1,24}USDT$' },
          strategy_id: { type: 'string', pattern: '^[a-z0-9][a-z0-9._-]{0,63}$' },
          strategy_version: {
            type: 'string',
            pattern: '^(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?$',
          },
          grant_digest: { type: 'string', pattern: '^[0-9a-f]{64}$' },
          evidence_digest: { type: 'string', pattern: '^[0-9a-f]{64}$' },
          target_exposure: { type: 'string', pattern: '^-?(0|0\\.[0-9]{1,18}|1(?:\\.0{1,18})?)$' },
          generation: { type: 'integer', minimum: 0 },
          reconciliation_revision: { type: 'integer', minimum: 0 },
        },
      },
      outputSchema: mainnetToolOutput('submit'),
      async run(args, exec) {
        if (
          Object.keys(args).length !== 9 ||
          typeof args.grant_digest !== 'string' ||
          !/^[0-9a-f]{64}$/u.test(args.grant_digest) ||
          typeof args.cycle_id !== 'string' ||
          !/^[A-Za-z0-9_.:-]{1,128}$/u.test(args.cycle_id) ||
          typeof args.symbol !== 'string' ||
          !/^[A-Z0-9]{1,24}USDT$/u.test(args.symbol) ||
          typeof args.strategy_id !== 'string' ||
          !/^[a-z0-9][a-z0-9._-]{0,63}$/u.test(args.strategy_id) ||
          typeof args.strategy_version !== 'string' ||
          !/^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?$/u.test(args.strategy_version) ||
          typeof args.evidence_digest !== 'string' ||
          !/^[0-9a-f]{64}$/u.test(args.evidence_digest) ||
          typeof args.target_exposure !== 'string' ||
          !/^-?(0|0\.[0-9]{1,18}|1(?:\.0{1,18})?)$/u.test(args.target_exposure) ||
          typeof args.generation !== 'number' ||
          !Number.isSafeInteger(args.generation) ||
          typeof args.reconciliation_revision !== 'number' ||
          !Number.isSafeInteger(args.reconciliation_revision)
        )
          return { ok: false, code: 'invalid_arguments' }
        const cycleId = args.cycle_id
        const reservation = aiScheduler.reserveDecisionReceipt(cycleId, 'mainnet_strategy')
        if (reservation?.kind === 'duplicate') return mainnet.strategyReceipt(cycleId, exec.signal)
        if (reservation?.kind !== 'reserved')
          return { ok: false, code: 'mainnet_request_already_pending', request_id: cycleId }
        const receipt = reservation.receipt
        try {
          if (
            mainnet.sessionId === undefined ||
            !receipt.beginDispatch({ kind: 'mainnet', requestId: cycleId, sessionId: mainnet.sessionId }, exec.signal)
          )
            return { ok: false, code: 'mainnet_cycle_not_authorized' }
          const result = await mainnet.strategyRequest(
            {
              environment: 'mainnet',
              session_id: mainnet.sessionId,
              request_id: cycleId,
              cycle_id: cycleId,
              symbol: args.symbol,
              strategy_id: args.strategy_id,
              strategy_version: args.strategy_version,
              grant_digest: args.grant_digest,
              evidence_digest: args.evidence_digest,
              target_exposure: args.target_exposure,
              generation: args.generation,
              reconciliation_revision: args.reconciliation_revision,
            },
            exec.signal,
          )
          if (result.ok) {
            receipt.commit(
              cycleId,
              result.data.outcome === 'refused' || result.data.outcome === 'risk_rejected' ? 'rejected' : 'queued',
            )
            return result
          }
          const recovered = await mainnet.strategyReceipt(cycleId, exec.signal)
          if (recovered.ok) {
            receipt.commit(
              cycleId,
              recovered.data.outcome === 'refused' || recovered.data.outcome === 'risk_rejected'
                ? 'rejected'
                : 'queued',
            )
            return recovered
          }
          if (
            recovered.code === 'not_found' &&
            ['conflict', 'invalid_request', 'forbidden', 'authentication_required'].includes(result.code)
          ) {
            receipt.commit(cycleId, 'rejected')
            return result
          }
          receipt.commit(cycleId, 'uncertain')
          return { ok: false, code: 'mainnet_request_unconfirmed', request_id: cycleId }
        } finally {
          receipt.release()
        }
      },
    }),
  )
}

function registerStrategySubmission({ ctx, tool, testnet, aiScheduler }: HostRuntime): void {
  ctx.tools.register(
    tool({
      name: 'quant_request_testnet_strategy',
      outputSchema: testnetToolOutput('submit'),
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
