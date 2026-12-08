/**
 * Bybit quant plugin, Host half.
 *
 * Registers five model-facing tools over one shared Bybit client and one shared
 * paper book, contributes a short prompt note, and serves one read-only JSON
 * route for the Web panel on the connection bridge, which carries the Web GUI's
 * Host/Origin fence and browser authentication:
 *
 *   GET /api/bybit-quant            ticker, candles, paper book, last backtest
 *   GET /api/bybit-quant?view=health  plugin and environment facts
 *
 * Safety: the panel reports read-only market/account state and the explicit
 * absence of an exchange execution authority.
 *
 * Tool definitions are plain objects with raw JSON Schema parameters, so the
 * bundle imports nothing from the dsh installation and installs as a
 * dependency-free linked directory.
 */
import { intervalLabel, normalizeCategory, normalizeInterval, normalizeSymbol } from './lib/bybit.js'
import { readManagedBybitAccount } from './lib/bybit-managed-authorization.js'
import { publicMarketSource } from './lib/public-market-source.js'
import manifest from '../package.json' with { type: 'json' }

import type { HostRuntime, PluginContext } from './host-runtime.js'

const PANEL_PATH = '/api/bybit-quant'
const PANEL_CACHE_MS = 4_000

export function registerPanel(ctx: PluginContext, runtime: HostRuntime): void {
  const {
    settings,
    runtimeMonitor,
    client,
    store,
    panelCache,
    logger,
    statusOfPaper,
    aiSummary,
    aiScheduler,
    aiCandidatePool,
  } = runtime
  const nativeTestnet =
    runtime.testnet.proposalConfigured && settings.env === 'testnet' && settings.aiBackgroundEnvironment === 'testnet'
  const nativeMainnet =
    runtime.mainnet.proposalConfigured && settings.env === 'live' && settings.aiBackgroundEnvironment === 'live'
  const executionAuthority = nativeMainnet
    ? ('native_mainnet_owner' as const)
    : nativeTestnet
      ? ('native_testnet_owner' as const)
      : ('unavailable' as const)
  const backgroundLoopMode = nativeMainnet
    ? ('native_mainnet_proposals' as const)
    : nativeTestnet
      ? ('native_testnet_requests' as const)
      : settings.env === 'live'
        ? ('mainnet_owner_unavailable' as const)
        : ('simulated_decisions_only' as const)
  const automation = nativeMainnet
    ? ('background_mainnet_proposals' as const)
    : nativeTestnet
      ? ('background_testnet_requests' as const)
      : settings.env === 'live'
        ? ('mainnet_owner_unavailable' as const)
        : ('background_simulated_decisions' as const)
  async function keysConfigured(): Promise<boolean> {
    try {
      return (await readManagedBybitAccount(ctx.credentials, settings.env)) !== undefined || client.hasCredentials
    } catch {
      return false
    }
  }
  // The panel reads through the connection bridge's exact Fetch route, so it
  // shares the Web GUI's Host/Origin fence and browser authentication instead
  // of exposing an unauthenticated webserver path.
  ctx.inject(['webServer', 'connection'], (webCtx) => {
    /** Snapshot for the Web panel: market, paper book, last backtest. */
    async function snapshot(request: Request): Promise<Response> {
      const url = new URL(request.url, 'http://localhost')
      const category = normalizeCategory(url.searchParams.get('category') ?? settings.defaultCategory)
      const symbol = normalizeSymbol(url.searchParams.get('symbol') ?? settings.defaultSymbol)
      const interval = normalizeInterval(url.searchParams.get('interval') ?? '60')
      const bars = Math.min(Math.max(Math.trunc(Number(url.searchParams.get('bars') ?? 160)), 40), 400)
      const loop = aiScheduler.snapshot()
      const key = `${category}:${symbol}:${interval}:${bars}`
      const cached = panelCache.get(key)
      const base = {
        ok: true,
        version: manifest.version,
        env: client.env,
        demoObservationConfigured: runtime.demo.configured,
        hasKeys: await keysConfigured(),
        automation: loop.enabled ? automation : ('conversation_only' as const),
        backgroundLoop: loop.state,
        backgroundLoopIntervalMs: loop.intervalMs,
        backgroundLoopEnvironment: loop.environment,
        backgroundLoopReason: loop.reason,
        backgroundLoopLastRun: loop.lastRun,
        backgroundLoopPendingRecovery: loop.pendingRecovery ?? [],
        backgroundLoopMode,
        executionAuthority,
        accountReadiness: 'unknown' as const,
        maxOrderNotionalUsd: settings.maxOrderNotionalUsd,
        symbol,
        category,
        interval: intervalLabel(interval),
        paper: await statusOfPaper(),
        lastBacktest: store.get().lastBacktest,
        lastSignal: store.get().lastSignal,
        ai: aiSummary(),
        aiCandidatePool: aiCandidatePool(),
      }
      if (cached !== undefined && cached.expires > Date.now())
        return Response.json({ ...base, ...cached.value, cached: true })
      try {
        const [ticker, candles] = await Promise.all([
          client.ticker({ category, symbol, signal: request.signal }),
          client.klines({ category, symbol, interval, limit: bars, signal: request.signal }),
        ])
        const value = {
          ticker,
          marketSource: publicMarketSource(client.marketBase),
          klines: candles.map((bar) => [bar.t, bar.o, bar.h, bar.l, bar.c, bar.v]),
          updatedAt: Date.now(),
        }
        panelCache.set(key, { value, expires: Date.now() + PANEL_CACHE_MS })
        if (panelCache.size > 24) {
          const oldest = panelCache.keys().next().value
          if (oldest !== undefined) panelCache.delete(oldest)
        }
        return Response.json({ ...base, ...value })
      } catch (error) {
        return Response.json({ ...base, ok: false, error: error instanceof Error ? error.message : String(error) })
      }
    }

    /** Diagnostics the panel's error state and a human can read. */
    async function health(request: Request) {
      const loop = aiScheduler.snapshot()
      const primaryReads = client.metrics
      const researchReads = runtime.researchMarket.client.metrics
      return {
        ok: true,
        engine: await runtime.engine.status(request.signal),
        version: manifest.version,
        env: client.env,
        demoObservationConfigured: runtime.demo.configured,
        tradingBase: client.tradingBase,
        hasKeys: await keysConfigured(),
        automation: loop.enabled ? automation : ('conversation_only' as const),
        backgroundLoop: loop.state,
        backgroundLoopIntervalMs: loop.intervalMs,
        backgroundLoopEnvironment: loop.environment,
        backgroundLoopReason: loop.reason,
        backgroundLoopLastRun: loop.lastRun,
        backgroundLoopPendingRecovery: loop.pendingRecovery ?? [],
        backgroundLoopMode,
        executionAuthority,
        accountReadiness: 'unknown' as const,
        maxOrderNotionalUsd: settings.maxOrderNotionalUsd,
        stateFile: store.file,
        credentialsFile: settings.credentialsFile,
        credentialsSource: settings.credentialsSource,
        paperStartingBalanceUsd: settings.paperBalanceUsd,
        tools: [
          'quant_get_engine_status',
          'quant_get_market_snapshot',
          'quant_get_testnet_observation',
          'quant_get_mainnet_observation',
          'bybit_test_connection',
          'bybit_get_account',
          'bybit_list_instruments',
          'bybit_get_market_data',
          'bybit_get_positions',
          'bybit_get_orders',
          'bybit_market',
          'bybit_account',
          'bybit_trade',
          'bybit_instruments',
          'quant_analyze_market',
          'quant_detect_market_regime',
          'quant_backtest',
          'quant_paper',
          'quant_list_strategies',
          'quant_get_strategy_details',
          'quant_select_strategy',
          'quant_get_strategy_performance',
          'quant_run_backtest',
          'quant_compare_strategies',
          'quant_research_factor',
          'quant_generate_strategy_candidate',
          'quant_evaluate_strategy_candidate',
          'quant_evaluate_model',
          'quant_get_research_report',
          'quant_get_portfolio',
          'quant_get_positions',
          'quant_get_orders',
          'quant_get_demo_order',
          'quant_get_demo_cancellation',
          'quant_start_paper_trading',
          'quant_stop_trading',
          'quant_emergency_stop',
          'quant_enable_live_trading',
          'quant_reduce_mainnet_position',
          'quant_watchlist',
          'quant_signals',
          'quant_brief',
          'quant_decide',
          'quant_review',
        ],
        ai: {
          startEquityUsd: settings.aiStartEquity,
          riskPerTradePct: settings.aiRiskPerTradePct,
          maxOpenPositions: settings.aiMaxOpenPositions,
        },
        runtime: {
          ...runtimeMonitor.snapshot(),
          uptimeSeconds: Math.floor(process.uptime()),
          marketDataLatencyMs: primaryReads.lastRequestLatencyMs,
          lastOrderLatencyMs: null,
          requests: primaryReads.requests,
          failures: primaryReads.failures,
          bybitReadLimits: {
            rateLimited: primaryReads.rateLimitedReads + researchReads.rateLimitedReads,
            cooldownSuppressed: primaryReads.cooldownSuppressedReads + researchReads.cooldownSuppressedReads,
          },
          websocket: {
            ...runtimeMonitor.snapshot().websocket,
            note: 'REST polling is active; WebSocket reconnect counters remain zero until a WebSocket adapter is configured.',
          },
        },
      }
    }

    webCtx.effect(
      () =>
        webCtx.connection.fetch.register({
          path: PANEL_PATH,
          methods: ['GET', 'HEAD'],
          requestBody: 'buffered',
          fetch: async (request) => {
            const view = new URL(request.url, 'http://localhost').searchParams.get('view')
            if (view === 'testnet') return Response.json(await runtime.testnet.status(request.signal))
            if (view === 'demo') {
              return Response.json(
                settings.env === 'demo'
                  ? await runtime.demo.status(request.signal)
                  : { ok: false, code: 'environment_mismatch' },
                { headers: { 'cache-control': 'no-store' } },
              )
            }
            if (view === 'mainnet') {
              return Response.json(
                settings.env === 'live'
                  ? await runtime.mainnet.status(request.signal, true)
                  : { ok: false, code: 'environment_mismatch' },
                { headers: { 'cache-control': 'no-store' } },
              )
            }
            if (view === 'trading-book') {
              const owner =
                settings.env === 'live' ? runtime.mainnet : settings.env === 'testnet' ? runtime.testnet : runtime.demo
              return Response.json(await owner.book(request.signal), { headers: { 'cache-control': 'no-store' } })
            }
            if (view === 'engine') {
              const symbol = new URL(request.url).searchParams.get('symbol')
              if (symbol !== null && !/^[A-Z0-9]{2,32}$/.test(symbol))
                return Response.json({ ok: false, code: 'invalid_arguments' }, { status: 400 })
              return Response.json(
                symbol === null
                  ? await runtime.engine.status(request.signal)
                  : await runtime.engine.market(symbol, request.signal),
              )
            }
            return view === 'health' ? Response.json(await health(request)) : snapshot(request)
          },
        }),
      'bybit-quant: panel route',
    )

    logger?.info(`panel route: ${PANEL_PATH}`)
  })
}
