import type { HostRuntime, ToolSpec } from './host-runtime.js'
import { BybitCredentialsUnavailable, BybitError, BybitReadRateLimit } from './lib/bybit-error.js'
import { INTERVALS, INTERVAL_ALIASES } from './lib/bybit-constants.js'
import { bybitReadOutput, enumString, object } from './lib/bybit-read-schema.js'
import { assetPattern, cursorPattern, InvalidBybitReadResponse } from './lib/bybit-read-wire.js'

class InvalidArguments extends Error {}
const categories = ['linear', 'spot'] as const
const kinds = ['ticker', 'kline', 'orderbook', 'trades', 'funding', 'instrument'] as const
const accountViews = ['balance', 'positions', 'orders', 'key'] as const

const categoryInput = enumString(categories)
const assetInput = { type: 'string', pattern: '^[A-Z0-9]{1,32}$' }
const cursorInput = { type: 'string', minLength: 1, maxLength: 512, pattern: cursorPattern.source }
const limitInput = (maximum: number) => ({ type: 'integer', minimum: 1, maximum })
const settlementInput = { symbol: assetInput, settleCoin: assetInput, cursor: cursorInput, limit: limitInput(50) }

function rejectUnless(condition: unknown): asserts condition {
  if (!condition) throw new InvalidArguments()
}

function option<T extends string>(value: unknown, allowed: readonly T[]): T {
  const result = allowed.find((item) => item === value)
  rejectUnless(result !== undefined)
  return result
}

function optionalToken(value: unknown, pattern = assetPattern): string | undefined {
  if (value === undefined) return undefined
  rejectUnless(typeof value === 'string' && pattern.test(value))
  return value
}

function limit(value: unknown, fallback: number, max: number): number {
  if (value === undefined) return fallback
  rejectUnless(typeof value === 'number' && Number.isInteger(value) && value >= 1 && value <= max)
  return value
}

function settlementPage(args: Record<string, unknown>, category: 'linear' | 'spot') {
  const symbol = optionalToken(args.symbol)
  const requestedSettleCoin = optionalToken(args.settleCoin)
  rejectUnless(requestedSettleCoin === undefined || (category === 'linear' && symbol === undefined))
  return {
    category,
    symbol,
    settleCoin: category === 'linear' && symbol === undefined ? (requestedSettleCoin ?? 'USDT') : undefined,
    limit: limit(args.limit, 20, 50),
    cursor: optionalToken(args.cursor, cursorPattern),
  }
}

const defaultMarketLimit = { ticker: 1, kline: 60, orderbook: 10, trades: 20, funding: 8, instrument: 1 }
const maxMarketLimit = { ticker: 1, kline: 200, orderbook: 50, trades: 60, funding: 50, instrument: 1 }

export function registerBybitReadTools({ ctx, tool, settings, client, researchMarket }: HostRuntime): void {
  const environment = client.env
  const dataEnvironment = environment === 'testnet' ? 'testnet' : 'live'
  const publicReads = (dataEnvironment === 'testnet' ? researchMarket.client : client).marketReads
  const signedReads = client.accountReads
  const signed = { ok: true, scope: 'signed', environment } as const
  const market = { ok: true, environment, dataEnvironment } as const

  function register(
    name: string,
    description: string,
    properties: Record<string, unknown>,
    outputSchema: Record<string, unknown>,
    run: ToolSpec['run'],
    required: string[] = [],
  ): void {
    ctx.tools.register(
      tool({
        name,
        description,
        parameters: object(properties, required),
        outputSchema,
        concurrent: true,
        async run(args, exec) {
          try {
            rejectUnless(Object.keys(args).every((key) => Object.hasOwn(properties, key)))
            if (exec.signal?.aborted) return { ok: false, code: 'cancelled', retCode: null }
            return await run(args, exec)
          } catch (error) {
            if (error instanceof InvalidArguments) return { ok: false, code: 'invalid_arguments' }
            if (exec.signal?.aborted) return { ok: false, code: 'cancelled', retCode: null }
            if (error instanceof BybitCredentialsUnavailable)
              return { ok: false, code: 'credentials_unavailable', retCode: null }
            if (error instanceof InvalidBybitReadResponse)
              return { ok: false, code: 'invalid_exchange_response', retCode: null }
            if (error instanceof BybitReadRateLimit)
              return {
                ok: false,
                code: error.outcome,
                retCode: error.retCode ?? null,
                retryAfterMs: error.retryAfterMs,
              }
            const retCode = error instanceof BybitError ? error.retCode : undefined
            return {
              ok: false,
              code: 'exchange_error',
              retCode: retCode !== undefined && Number.isSafeInteger(retCode) && retCode !== 0 ? retCode : null,
            }
          }
        },
      }),
    )
  }

  register(
    'bybit_account',
    'Read the configured Bybit account: wallet balance, open positions, open orders, or key permission and expiry status.',
    { view: enumString(accountViews), category: categoryInput, symbol: { type: 'string' } },
    bybitReadOutput.legacyAccount,
    async (args, { signal }) => {
      const view = option(args.view, accountViews)
      const category = option(args.category === undefined ? settings.defaultCategory : args.category, categories)
      const symbol = optionalToken(
        typeof args.symbol === 'string' ? args.symbol.trim().toUpperCase() : args.symbol,
        /^[A-Z0-9]{2,20}$/u,
      )
      const scope = { view, env: environment }
      if (view === 'balance') return { ...scope, ...(await client.walletBalance({ signal })) }
      if (view === 'key') return { ...scope, ...(await client.apiKeyInfo({ signal })) }
      const query = { category, ...(symbol === undefined ? {} : { symbol }), signal }
      const selected = { ...scope, category, symbol: symbol ?? 'all' }
      if (view === 'positions') {
        rejectUnless(category === 'linear')
        return { ...selected, positions: await client.positions(query) }
      }
      return { ...selected, orders: await client.openOrders(query) }
    },
    ['view'],
  )

  register(
    'bybit_test_connection',
    'Check public Bybit server time or explicitly check signed account access. Read only.',
    { scope: enumString(['public', 'signed']) },
    bybitReadOutput.connection,
    async (args, { signal }) => {
      const started = performance.now()
      const scope = option(args.scope === undefined ? 'public' : args.scope, ['public', 'signed'])
      if (scope === 'signed') {
        const result = await signedReads.connection(signal)
        return { ...signed, ...result, latencyMs: Math.round(performance.now() - started) }
      }
      const result = await publicReads.connection(signal)
      return { ...market, scope, ...result, latencyMs: Math.round(performance.now() - started) }
    },
  )

  register(
    'bybit_get_account',
    'Read the configured Bybit unified account balance using the Host credential store. Optionally filter by one coin.',
    { coin: assetInput },
    bybitReadOutput.account,
    async (args, { signal }) => {
      return { ...signed, ...(await signedReads.account(optionalToken(args.coin), signal)) }
    },
  )

  register(
    'bybit_list_instruments',
    'Read Bybit spot or linear instrument metadata. Linear pages use nextCursor. Spot supports symbol or baseCoin filtering and reports truncation.',
    { category: categoryInput, symbol: assetInput, baseCoin: assetInput, limit: limitInput(200), cursor: cursorInput },
    bybitReadOutput.instruments,
    async (args, { signal }) => {
      const category = option(args.category === undefined ? settings.defaultCategory : args.category, categories)
      const symbol = optionalToken(args.symbol)
      const baseCoin = optionalToken(args.baseCoin)
      const cursor = optionalToken(args.cursor, cursorPattern)
      rejectUnless(symbol === undefined || (baseCoin === undefined && cursor === undefined))
      rejectUnless(category === 'linear' || cursor === undefined)
      const result = await publicReads.instruments(
        { category, symbol, baseCoin, cursor, limit: limit(args.limit, 50, 200) },
        signal,
      )
      return { ...market, category, ...result }
    },
  )

  register(
    'bybit_get_market_data',
    'Read a Bybit ticker, full requested candle page, order book, recent public trades, perpetual funding history or instrument rules. Funding rates are fractions.',
    {
      kind: enumString(kinds),
      category: categoryInput,
      symbol: assetInput,
      interval: enumString([...INTERVALS, ...Object.keys(INTERVAL_ALIASES)]),
      limit: limitInput(200),
    },
    bybitReadOutput.market,
    async (args, { signal }) => {
      const kind = option(args.kind, kinds)
      const category = option(args.category === undefined ? settings.defaultCategory : args.category, categories)
      const symbol = optionalToken(args.symbol) ?? settings.defaultSymbol
      rejectUnless(kind === 'kline' || args.interval === undefined)
      rejectUnless((kind !== 'ticker' && kind !== 'instrument') || args.limit === undefined)
      rejectUnless(kind !== 'funding' || category === 'linear')
      const interval =
        args.interval === undefined ? '60' : option(args.interval, [...INTERVALS, ...Object.keys(INTERVAL_ALIASES)])
      const rowLimit = limit(args.limit, defaultMarketLimit[kind], maxMarketLimit[kind])
      const scope = { category, symbol }
      const summary = { ...market, ...scope, kind }
      switch (kind) {
        case 'ticker':
          return { ...summary, data: await publicReads.ticker(scope, signal) }
        case 'kline':
          return {
            ...summary,
            data: await publicReads.kline(scope, INTERVAL_ALIASES[interval] ?? interval, rowLimit, signal),
          }
        case 'orderbook':
          return { ...summary, data: await publicReads.orderbook(scope, rowLimit, signal) }
        case 'trades':
          return { ...summary, data: await publicReads.recentTrades(scope, rowLimit, signal) }
        case 'funding':
          return { ...summary, data: await publicReads.funding(scope, rowLimit, signal) }
        case 'instrument':
          return { ...summary, data: await publicReads.instrument(scope, signal) }
      }
    },
    ['kind'],
  )

  register(
    'bybit_get_positions',
    'Read one page of open linear Bybit positions. Filter by symbol or settlement coin (USDT by default).',
    settlementInput,
    bybitReadOutput.positions,
    async (args, { signal }) => {
      const scope = settlementPage(args, 'linear')
      return {
        ...signed,
        category: scope.category,
        symbol: scope.symbol ?? null,
        settleCoin: scope.settleCoin ?? null,
        ...(await signedReads.positions(scope, signal)),
      }
    },
  )

  register(
    'bybit_get_orders',
    'Read one page of open Bybit orders, including conditional orders. Linear defaults to USDT. Spot can omit the symbol.',
    { category: categoryInput, ...settlementInput },
    bybitReadOutput.orders,
    async (args, { signal }) => {
      const category = option(args.category === undefined ? settings.defaultCategory : args.category, categories)
      const scope = settlementPage(args, category)
      return {
        ...signed,
        category,
        symbol: scope.symbol ?? null,
        settleCoin: scope.settleCoin ?? null,
        ...(await signedReads.orders(scope, signal)),
      }
    },
  )
}
