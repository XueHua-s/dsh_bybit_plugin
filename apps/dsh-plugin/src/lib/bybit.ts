/**
 * Minimal Bybit v5 REST client for the Bybit quant plugin.
 *
 * Public market data defaults to the live endpoint so demo/testnet accounts
 * still see real prices; network tests can bind it to their public environment.
 * Signed calls go to `env`. No dependency ships with this module: it uses the
 * runtime's global `fetch`, `node:crypto`, and `AbortSignal`.
 */
import { createHmac } from 'node:crypto'
import type {
  Env,
  Category,
  Candle,
  Ticker,
  OrderBookSnapshot,
  FundingRate,
  Instrument,
  WalletBalance,
  Position,
  OpenOrder,
} from './bybit-types.js'
import { ENDPOINTS, MARKET_ENDPOINT } from './bybit-constants.js'
import { BybitCredentialsUnavailable, BybitError } from './bybit-error.js'
import { createBybitAccountReads, type ApiKeyInfo, type WalletAccountType } from './bybit-read-account.js'
import { BybitReadLimits } from './bybit-read-limits.js'
import { requestBybitEnvelope } from './bybit-transport.js'
import { createBybitMarketReads } from './bybit-read-market.js'
import { mapInstrument, mapLevels, mapTicker, number as num, toQuery } from './bybit-format.js'
export {
  formatQuantity,
  intervalLabel,
  intervalMs,
  normalizeCategory,
  normalizeInterval,
  normalizeSymbol,
  trimNumber,
} from './bybit-format.js'
export { BybitError } from './bybit-error.js'
export { ENDPOINTS, INTERVALS, MARKET_ENDPOINT, MARKET_ENDPOINTS } from './bybit-constants.js'
export type { ApiKeyInfo } from './bybit-read-account.js'
export type {
  Env,
  Category,
  Candle,
  Ticker,
  OrderBookSnapshot,
  FundingRate,
  Instrument,
  WalletBalance,
  Position,
  OpenOrder,
} from './bybit-types.js'

type SigningCredentials = { apiKey: string; apiSecret: string }
type BybitRead = {
  method: 'GET'
  base: string
  path: string
  params?: Record<string, unknown>
  signed?: boolean
  credentials?: SigningCredentials | undefined
  signal?: AbortSignal | undefined
}

/** Bybit REST client bound to one environment and one API key pair. */
export class BybitClient {
  #options: {
    env: Env
    marketEndpoint: string
    apiKey: string | undefined
    apiSecret: string | undefined
    recvWindow: number
    timeoutMs: number
  }
  #resolveCredentials: (() => Promise<{ apiKey?: string | undefined; apiSecret?: string | undefined }>) | undefined
  #observeRequest:
    | ((metric: { operation: string; signed: boolean; ok: boolean; latencyMs: number; status?: number }) => void)
    | undefined
  #observeQueue: ((depth: number) => void) | undefined
  readonly #readLimits = new BybitReadLimits()
  #inFlight = 0
  #metrics = {
    requests: 0,
    failures: 0,
    lastRequestLatencyMs: null as number | null,
    lastSuccessAt: null as number | null,
    lastErrorAt: null as number | null,
  }

  constructor(
    options: {
      env?: Env
      marketEndpoint?: string
      apiKey?: string | undefined
      apiSecret?: string | undefined
      recvWindow?: number
      timeoutMs?: number
      resolveCredentials?: () => Promise<{ apiKey?: string | undefined; apiSecret?: string | undefined }>
      observeRequest?: (metric: {
        operation: string
        signed: boolean
        ok: boolean
        latencyMs: number
        status?: number
      }) => void
      observeQueue?: (depth: number) => void
    } = {},
  ) {
    const env = options.env ?? 'demo'
    if (!Object.hasOwn(ENDPOINTS, env)) throw new BybitError(`unknown env "${env}"; use live, demo, or testnet`)
    this.#options = {
      env,
      marketEndpoint: options.marketEndpoint ?? MARKET_ENDPOINT,
      apiKey: options.apiKey,
      apiSecret: options.apiSecret,
      recvWindow: options.recvWindow ?? 5000,
      timeoutMs: options.timeoutMs ?? 15000,
    }
    this.#resolveCredentials = options.resolveCredentials
    this.#observeRequest = options.observeRequest
    this.#observeQueue = options.observeQueue
  }

  /** Selected trading environment. */
  get env(): Env {
    return this.#options.env
  }

  /** Base URL used for account and order endpoints. */
  get tradingBase(): string {
    return ENDPOINTS[this.#options.env]
  }

  /** Base URL used for read-only public market calls. */
  get marketBase(): string {
    return this.#options.marketEndpoint
  }

  /** Whether an API key pair is configured. */
  get hasCredentials(): boolean {
    return Boolean(this.#options.apiKey && this.#options.apiSecret)
  }

  /** Replace in-memory credentials resolved for the current operation. */
  setCredentials(apiKey: string | undefined, apiSecret: string | undefined): void {
    this.#options.apiKey = apiKey
    this.#options.apiSecret = apiSecret
  }

  /** Read-only operational metrics; never contains key material or payloads. */
  get metrics() {
    return { ...this.#metrics, ...this.#readLimits.metrics }
  }

  /** Perform one request and unwrap Bybit's envelope. */
  async #request(input: BybitRead): Promise<Record<string, unknown>> {
    this.#inFlight += 1
    this.#observeQueue?.(this.#inFlight)
    try {
      return await this.#performRequest(input)
    } finally {
      this.#inFlight = Math.max(0, this.#inFlight - 1)
      this.#observeQueue?.(this.#inFlight)
    }
  }

  async #performRequest({
    method,
    base,
    path,
    params = {},
    signed = false,
    credentials,
    signal,
  }: BybitRead): Promise<Record<string, unknown>> {
    const startedAt = Date.now()
    const recordMetric = (ok: boolean) => {
      const latencyMs = Date.now() - startedAt
      this.#metrics = {
        requests: this.#metrics.requests + 1,
        failures: this.#metrics.failures + (ok ? 0 : 1),
        lastRequestLatencyMs: latencyMs,
        lastSuccessAt: ok ? Date.now() : this.#metrics.lastSuccessAt,
        lastErrorAt: ok ? this.#metrics.lastErrorAt : Date.now(),
      }
      this.#observeRequest?.({ operation: path, signed, ok, latencyMs })
    }
    const query = toQuery(params)
    const url = `${base}${path}${query === '' ? '' : `?${query}`}`
    const headers: Record<string, string> = { accept: 'application/json' }
    if (signed) {
      const { apiKey, apiSecret } = credentials ?? (await this.#signingCredentials())
      const timestamp = Date.now().toString()
      const signature = createHmac('sha256', apiSecret)
        .update(`${timestamp}${apiKey}${String(this.#options.recvWindow)}${query}`)
        .digest('hex')
      headers['X-BAPI-API-KEY'] = apiKey
      headers['X-BAPI-SIGN'] = signature
      headers['X-BAPI-TIMESTAMP'] = timestamp
      headers['X-BAPI-RECV-WINDOW'] = String(this.#options.recvWindow)
    }

    const timeout = AbortSignal.timeout(this.#options.timeoutMs)
    const composed = signal === undefined ? timeout : AbortSignal.any([signal, timeout])
    return requestBybitEnvelope({
      url,
      path,
      method,
      headers,
      signal: composed,
      readLimits: this.#readLimits,
      recordMetric,
    })
  }

  async #signingCredentials(): Promise<SigningCredentials> {
    const resolved = await this.#resolveCredentials?.()
    if (resolved !== undefined) this.setCredentials(resolved.apiKey, resolved.apiSecret)
    const { apiKey, apiSecret } = resolved ?? this.#options
    if (!apiKey || !apiSecret)
      throw new BybitCredentialsUnavailable(
        'this call needs a Bybit API key; set the environment-scoped variables or the plugin config fields',
      )
    return { apiKey, apiSecret }
  }

  /** Public market request on the live venue. */
  async publicRequest(
    path: string,
    params: Record<string, unknown>,
    signal?: AbortSignal | undefined | undefined,
  ): Promise<Record<string, unknown>> {
    return this.#request({ method: 'GET', base: this.#options.marketEndpoint, path, params, signal })
  }

  /**
   * Signed read on the selected environment. Exchange writes belong to the
   * engine-owned execution authority and are intentionally unavailable here.
   */
  async #signedGet(
    path: string,
    params: Record<string, unknown>,
    signal?: AbortSignal | undefined,
    credentials?: SigningCredentials,
  ): Promise<Record<string, unknown>> {
    return this.#request({ method: 'GET', base: this.tradingBase, path, params, signed: true, signal, credentials })
  }

  readonly accountReads = createBybitAccountReads(
    (path, query, signal) => this.#signedGet(path, query, signal),
    async () => {
      const credentials = await this.#signingCredentials()
      return (path, query, signal) => this.#signedGet(path, query, signal, credentials)
    },
  )

  readonly marketReads = createBybitMarketReads((path, query, signal) => this.publicRequest(path, query, signal))

  /** 24h ticker snapshot for one symbol. */
  async ticker({
    category,
    symbol,
    signal,
  }: {
    category: Category
    symbol: string
    signal?: AbortSignal | undefined
  }): Promise<Ticker> {
    const result = await this.publicRequest('/v5/market/tickers', { category, symbol }, signal)
    const row = (result.list as Array<Record<string, unknown>> | undefined)?.[0]
    if (row === undefined) throw new BybitError(`Bybit returned no ticker for ${symbol}`)
    return mapTicker(row, category)
  }

  /** One public 24-hour market snapshot for every symbol in a category. */
  async tickers({ category, signal }: { category: Category; signal?: AbortSignal | undefined }): Promise<Ticker[]> {
    const result = await this.publicRequest('/v5/market/tickers', { category }, signal)
    const rows = Array.isArray(result.list) ? (result.list as Array<Record<string, unknown>>) : []
    return rows.map((row) => mapTicker(row, category))
  }

  /** Candles as oldest-first bars. Bybit returns newest first; this reverses it. */
  async klines({
    category,
    symbol,
    interval,
    limit = 200,
    signal,
  }: {
    category: Category
    symbol: string
    interval: string
    limit?: number
    signal?: AbortSignal | undefined | undefined
  }): Promise<Candle[]> {
    const result = await this.publicRequest(
      '/v5/market/kline',
      { category, symbol, interval, limit: Math.min(Math.max(Math.trunc(limit), 2), 1000) },
      signal,
    )
    const rows = Array.isArray(result.list) ? (result.list as string[][]) : []
    const bars: Candle[] = rows.map((row) => ({
      t: Number(row[0]),
      o: num(row[1]),
      h: num(row[2]),
      l: num(row[3]),
      c: num(row[4]),
      v: num(row[5]),
    }))
    bars.sort((left, right) => left.t - right.t)
    return bars
  }

  /** Top-of-book depth for one symbol. */
  async orderbook({
    category,
    symbol,
    limit = 10,
    signal,
  }: {
    category: Category
    symbol: string
    limit?: number
    signal?: AbortSignal | undefined
  }): Promise<OrderBookSnapshot> {
    const result = await this.publicRequest(
      '/v5/market/orderbook',
      { category, symbol, limit: Math.min(Math.max(Math.trunc(limit), 1), 50) },
      signal,
    )
    return {
      symbol,
      category,
      bids: mapLevels(result.b),
      asks: mapLevels(result.a),
      time: Number(result.ts ?? Date.now()),
    }
  }

  /** Recent funding settlements for a perpetual. */
  async funding({
    category,
    symbol,
    limit = 8,
    signal,
  }: {
    category: Category
    symbol: string
    limit?: number
    signal?: AbortSignal | undefined
  }): Promise<FundingRate[]> {
    const result = await this.publicRequest(
      '/v5/market/funding/history',
      { category, symbol, limit: Math.min(Math.max(Math.trunc(limit), 1), 50) },
      signal,
    )
    const rows = Array.isArray(result.list) ? (result.list as Array<Record<string, unknown>>) : []
    return rows.map((row) => ({
      symbol: String(row.symbol),
      ratePct: num(row.fundingRate) * 100,
      time: Number(row.fundingRateTimestamp),
    }))
  }

  /** Contract or spot instrument metadata, including quantity and price steps. */
  async instrument({
    category,
    symbol,
    signal,
  }: {
    category: Category
    symbol: string
    signal?: AbortSignal | undefined
  }): Promise<Instrument> {
    const result = await this.publicRequest('/v5/market/instruments-info', { category, symbol }, signal)
    const row = (result.list as Array<Record<string, unknown>> | undefined)?.[0]
    if (row === undefined) throw new BybitError(`unknown ${category} symbol ${symbol}`)
    return mapInstrument(row, category)
  }

  /** Read the complete Bybit instrument catalogue, following every cursor page. */
  async instruments({
    category,
    limit = 1000,
    signal,
  }: {
    category: Category
    limit?: number
    signal?: AbortSignal | undefined
  }): Promise<Instrument[]> {
    const instruments = new Map<string, Instrument>()
    const cursors = new Set<string>()
    let cursor: string | undefined
    for (let page = 0; page < 20; page += 1) {
      const result = await this.publicRequest('/v5/market/instruments-info', { category, limit, cursor }, signal)
      const rows = Array.isArray(result.list) ? (result.list as Array<Record<string, unknown>>) : []
      for (const row of rows) {
        const instrument = mapInstrument(row, category)
        instruments.set(instrument.symbol, instrument)
      }
      const next = typeof result.nextPageCursor === 'string' ? result.nextPageCursor : ''
      if (next === '') return [...instruments.values()]
      if (cursors.has(next)) throw new BybitError('Bybit repeated an instrument catalogue cursor; discovery stopped')
      cursors.add(next)
      cursor = next
    }
    throw new BybitError('Bybit instrument catalogue exceeded the safe 20-page discovery limit')
  }

  /**
   * Wallet balance. A key belongs to either a Unified Trading Account or a
   * classic one, so the unified view is tried first and the answer reports which
   * account type replied.
   */
  async walletBalance({
    accountType,
    signal,
  }: { accountType?: WalletAccountType; signal?: AbortSignal | undefined } = {}): Promise<WalletBalance> {
    return this.accountReads.walletBalance(accountType, signal)
  }

  /** Credential-free key status for the compatibility account tool. */
  async apiKeyInfo({ signal }: { signal?: AbortSignal | undefined } = {}): Promise<ApiKeyInfo> {
    return this.accountReads.apiKeyInfo(signal)
  }

  /** Open perpetual positions. */
  async positions({
    category = 'linear',
    symbol,
    signal,
  }: { category?: Category; symbol?: string; signal?: AbortSignal | undefined } = {}): Promise<Position[]> {
    if (category !== 'linear') throw new BybitError('Bybit positions require a linear instrument')
    const { positions } = await this.accountReads.positions(
      { category, symbol, settleCoin: symbol === undefined ? 'USDT' : undefined, limit: 20 },
      signal,
    )
    return positions.map((position) => ({
      symbol: position.symbol,
      side: position.side,
      size: Number(position.size),
      avgPrice: Number(position.avgPrice),
      markPrice: Number(position.markPrice),
      leverage: Number(position.leverage),
      unrealizedPnlUsd: Number(position.unrealisedPnl),
      liquidationPrice: Number(position.liquidationPrice) || undefined,
      takeProfit: Number(position.takeProfit) || undefined,
      stopLoss: Number(position.stopLoss) || undefined,
    }))
  }

  /** Open orders. */
  async openOrders({
    category = 'linear',
    symbol,
    signal,
  }: { category?: Category; symbol?: string; signal?: AbortSignal | undefined } = {}): Promise<OpenOrder[]> {
    const settleCoin = category === 'linear' && symbol === undefined ? 'USDT' : undefined
    const { orders } = await this.accountReads.orders({ category, symbol, settleCoin, limit: 20 }, signal)
    return orders.map((order) => ({
      orderId: order.orderId,
      symbol: order.symbol,
      side: order.side,
      orderType: order.orderType,
      qty: Number(order.qty),
      price: Number(order.price) || undefined,
      triggerPrice: Number(order.triggerPrice) || undefined,
      orderStatus: order.status,
      createdTime: order.createdTimeMs,
    }))
  }
}
