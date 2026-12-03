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
 * Safety: exchange writes are unavailable until the engine-owned native
 * execution authority is connected. The conversation tools keep previews and
 * the panel reports that no exchange writer is active.
 *
 * Tool definitions are plain objects with raw JSON Schema parameters, so the
 * bundle imports nothing from the dsh installation and installs as a
 * dependency-free linked directory.
 */
import { createEngine } from './lib/engine.js'
import { createPaperEngine } from './lib/engine-paper.js'
import { createTestnetObserver } from './lib/engine-testnet.js'
import { createDemoObserver } from './lib/engine-demo.js'
import { createMainnetObserver } from './lib/engine-mainnet.js'
import { BybitClient, MARKET_ENDPOINTS, normalizeCategory } from './lib/bybit.js'

import { createStore } from './lib/state.js'
import { paperStatus, positionKey } from './lib/paper.js'

import { createRuntimeMonitor } from './lib/monitor.js'
import type { DecisionTrack } from './lib/ai-types.js'
import type { Category, Instrument } from './lib/bybit.js'
import { resolveSettings, clean, selectCredentialPair } from './lib/host-config.js'
import {
  readManagedBybitAccount,
  type BybitAuthorizationService,
  type BybitCredentialRecords,
} from './lib/bybit-managed-authorization.js'
import { createTrack, markedEquity, rollDay, scoreTrack } from './lib/ai.js'
import { BYBIT_QUANT_SYSTEM_PROMPT_V4 } from './prompts/bybit-quant/v4.js'
import { createAiScheduler, type AgentServices } from './lib/ai-scheduler.js'
import { agentTelemetryPort, startAgentTelemetry } from './lib/agent-telemetry.js'
import type { ProductSkillService } from './lib/product-skills.js'
import type { RepositoryTargetEvents } from './lib/repository-reference-target.js'
import { createAiUniverseService, type AiUniverse } from './lib/ai-universe.js'
import { dirname, join } from 'node:path'
import { createResearchTeam } from './lib/research-team.js'
import type { PaperFixtureSnapshot } from '@bybit-quant/quant-api-client'
import manifest from '../package.json' with { type: 'json' }

/** Authenticated exact Fetch route the Web panel polls (`?view=health` for facts). */

/** Cooperative tool budget in ms. */
const TOOL_TIMEOUT_MS = 20_000

/** Panel market data is reused for this long so a 5s poll stays cheap. */

/** Output declaration shared by every tool: one formatted JSON text block. */
const TEXT_OUTPUT = {
  schema: { type: 'object', additionalProperties: true as const },
  render: (_args: Record<string, unknown>, value: unknown) => [
    { type: 'text' as const, text: JSON.stringify(value, null, 2) },
  ],
}

export type ToolExecution = { signal?: AbortSignal; agent?: unknown; callId?: string }
type ToolRun = (args: Record<string, unknown>, exec: ToolExecution) => Promise<unknown>
export type ToolSpec = {
  name: string
  description: string
  parameters: Record<string, unknown>
  outputSchema?: Record<string, unknown>
  run: ToolRun
  concurrent?: boolean
  timeoutMs?: number
}
export type ToolDefinition = Omit<ToolSpec, 'run' | 'concurrent' | 'outputSchema' | 'timeoutMs'> & {
  output: { schema: Record<string, unknown>; render: typeof TEXT_OUTPUT.render }
  timeoutMs: number
  isConcurrencySafe?: () => true
  execute(args: Record<string, unknown> | undefined, exec: ToolExecution): Promise<unknown>
}
type PluginLogger = { info(message: string): void; warn?(message: string): void; error?(message: string): void }
type WebRoute = {
  path: string
  methods: string[]
  requestBody: 'buffered' | 'streaming'
  fetch(request: Request): Response | Promise<Response>
}
type WebContext = {
  effect(effect: () => void | (() => void | Promise<void>), label?: string): void
  connection: { fetch: { register(route: WebRoute): void | (() => void | Promise<void>) } }
}
type OptionalHostServices = {
  agents: AgentServices['agents']
  agentDefaultModel: AgentServices['agentDefaultModel']
  skills: ProductSkillService
  authorization: BybitAuthorizationService
}
export type PluginContext = {
  on?: NonNullable<RepositoryTargetEvents['on']>
  get?(name: 'approval'):
    | {
        request(input: {
          agent: object
          toolName: string
          callId: string
          reason: string
          signal: AbortSignal
        }): Promise<unknown>
      }
    | undefined
  logger?(name: string): PluginLogger | undefined
  credentials?: BybitCredentialRecords & { resolve(name: string): Promise<{ value?: string } | undefined> }
  systemPrompt: { section(section: { name: string; order: number; text: string }): void }
  tools: { register(definition: ToolDefinition): void }
  effect(effect: () => void | (() => void | Promise<void>), label?: string): void
  inject(dependencies: string[], callback: (context: WebContext & Partial<OptionalHostServices>) => void): void
}

/** Cordis plugin name used by loader diagnostics. */
export const name = 'bybit-quant'

/** Services the plugin needs; `webServer` is injected separately as optional. */
export const inject = ['tools', 'systemPrompt', 'credentials']

/** Build a registry definition with the shared output rendering. */
function tool(definition: ToolSpec): ToolDefinition {
  return {
    name: definition.name,
    description: definition.description,
    parameters: definition.parameters,
    output: definition.outputSchema === undefined ? TEXT_OUTPUT : { ...TEXT_OUTPUT, schema: definition.outputSchema },
    timeoutMs: definition.timeoutMs ?? TOOL_TIMEOUT_MS,
    ...(definition.concurrent === true ? { isConcurrencySafe: () => true } : {}),
    async execute(args, exec) {
      if (args !== undefined && (args === null || typeof args !== 'object' || Array.isArray(args)))
        return { ok: false, code: 'invalid_arguments' }
      const value = await definition.run(args ?? {}, exec)
      return clean(value)
    },
  }
}

/**
 * Register the tools, prompt note, and panel routes.
 * @param {import('@deepseek-ai/cordis').Context} ctx
 * @param {Record<string, unknown>} [config]
 */
export function createHostRuntime(ctx: PluginContext, config: Record<string, unknown> = {}) {
  // Validate the service destination before resolving any legacy credential source.
  const telemetryPort = agentTelemetryPort(config.telemetryPort)
  const paper = createPaperEngine(config)
  const engine = createEngine(config)
  const testnet = createTestnetObserver(config)
  const demo = createDemoObserver(config)
  const mainnet = createMainnetObserver(config)
  const settings = resolveSettings(config)
  const researchTeam = createResearchTeam({ directory: join(dirname(settings.stateFile), 'research-team') })
  const logger = ctx.logger?.('bybit-quant')
  const aiScheduler = createAiScheduler({
    enabled: settings.aiBackgroundLoopEnabled,
    aiEnabled: settings.aiEnabled,
    environment: settings.env === 'live' ? 'live' : settings.env === 'demo' ? 'demo' : settings.aiBackgroundEnvironment,
    intervalMs: settings.aiBackgroundLoopIntervalMs,
    stateFile: settings.stateFile,
    onOwnershipAcquired: () => store.refresh(),
    async reconcileDispatch(dispatch, signal) {
      if (dispatch.kind === 'local') {
        return store.get().ai?.decisions.some((decision) => decision.id === dispatch.requestId) === true
      }
      if (dispatch.kind === 'testnet' && dispatch.sessionId === testnet.sessionId) {
        const result = await testnet.strategyReceipt(dispatch.requestId, signal)
        return (
          result.ok && result.data.session_id === dispatch.sessionId && result.data.request_id === dispatch.requestId
        )
      }
      if (dispatch.kind === 'paper' && dispatch.sessionId === settings.paperSessionId) {
        const result = await paper.cycleRequest(dispatch.requestId, signal)
        return (
          result.ok &&
          result.data.request_id === dispatch.requestId &&
          ['filled', 'abstained', 'rejected', 'risk_rejected'].includes(result.data.status)
        )
      }
      return false
    },
    nativeTestnet:
      testnet.proposalConfigured && settings.env === 'testnet' && settings.aiBackgroundEnvironment === 'testnet',
    ...(testnet.configured && settings.env === 'testnet' && settings.aiBackgroundEnvironment === 'testnet'
      ? { entryGate: testnet.entryGate }
      : {}),
    onError: (message) => logger?.warn?.(`AI background loop: ${message}`),
  })
  ctx.inject(['agents', 'agentDefaultModel'], (services) => {
    if (services.agents !== undefined && services.agentDefaultModel !== undefined) {
      aiScheduler.configure({ agents: services.agents, agentDefaultModel: services.agentDefaultModel })
      researchTeam.configure({ agents: services.agents, agentDefaultModel: services.agentDefaultModel })
    }
  })
  ctx.effect(() => {
    const researchAvailability = !settings.aiEnabled
      ? 'disabled'
      : settings.env !== 'testnet'
        ? 'environment_rejected'
        : null
    const stopTelemetry =
      telemetryPort === undefined
        ? undefined
        : startAgentTelemetry(
            telemetryPort,
            settings.env,
            () => ({
              background: aiScheduler.snapshot(),
              research:
                researchAvailability === null
                  ? researchTeam.runtimeStatus()
                  : { state: researchAvailability, runningRoles: 0, lastOutcome: null },
            }),
            (event) => logger?.warn?.(JSON.stringify({ event, signal: 'metrics' })),
          )
    return async () => {
      const results = await Promise.allSettled([aiScheduler.dispose(), researchTeam.close()])
      await stopTelemetry?.()
      if (results.some((result) => result.status === 'rejected')) throw new Error('agent_shutdown_incomplete')
    }
  }, 'bybit-quant: Agent runtime shutdown')
  ctx.effect(() => () => paper.close(), 'bybit-quant: native paper client shutdown')
  ctx.effect(() => () => engine.close(), 'bybit-quant: engine client shutdown')
  ctx.effect(() => () => testnet.close(), 'bybit-quant: Testnet observation shutdown')
  ctx.effect(() => () => demo.close(), 'bybit-quant: Demo observation shutdown')
  ctx.effect(() => () => mainnet.close(), 'bybit-quant: Mainnet observation shutdown')
  const runtimeMonitor = createRuntimeMonitor({ websocketEnabled: false })
  const client = new BybitClient({
    env: settings.env,
    apiKey: settings.fallbackApiKey,
    apiSecret: settings.fallbackApiSecret,
    recvWindow: settings.recvWindow,
    timeoutMs: settings.timeoutMs,
    observeRequest: (metric) => runtimeMonitor.observeRequest(metric),
    observeQueue: (depth) => runtimeMonitor.observeQueue(depth),
    resolveCredentials: async () => {
      const credentialStore = ctx.credentials
      const managed = await readManagedBybitAccount(credentialStore, settings.env)
      if (managed !== undefined) {
        settings.credentialsSource = 'harness OAuth authorization'
        return { apiKey: managed.apiKey, apiSecret: managed.apiSecret }
      }
      if (credentialStore !== undefined && typeof credentialStore.resolve === 'function') {
        const [key, secret] = await Promise.all([
          credentialStore.resolve(settings.apiKeyEnv),
          credentialStore.resolve(settings.apiSecretEnv),
        ])
        if (!key && !secret && settings.fallbackCredentialError) throw new Error(settings.fallbackCredentialError)
        const selected = selectCredentialPair(key?.value, secret?.value, {
          apiKey: settings.fallbackApiKey,
          apiSecret: settings.fallbackApiSecret,
          source: settings.fallbackCredentialSource,
        })
        settings.credentialsSource = selected.source
        return { apiKey: selected.apiKey, apiSecret: selected.apiSecret }
      }
      if (settings.fallbackCredentialError) throw new Error(settings.fallbackCredentialError)
      return { apiKey: settings.fallbackApiKey, apiSecret: settings.fallbackApiSecret }
    },
  })
  const aiUniverse = createAiUniverseService({
    instruments: (input) => client.instruments(input),
    tickers: (input) => client.tickers(input),
  })
  const researchClient = new BybitClient({
    env: 'testnet',
    marketEndpoint: MARKET_ENDPOINTS.testnet,
    timeoutMs: settings.timeoutMs,
  })
  const researchUniverse = createAiUniverseService({
    instruments: (input) => researchClient.instruments(input),
    tickers: (input) => researchClient.tickers(input),
  })
  const store = createStore({
    file: settings.stateFile,
    startingBalance: settings.paperBalanceUsd,
    environment: settings.env,
    ...(settings.legacyStateFile ? { readOnlyFallback: settings.legacyStateFile } : {}),
  })
  /** Short-lived panel cache keyed by market and interval. */
  const panelCache = new Map<string, { value: Record<string, unknown>; expires: number }>()
  /** Instrument metadata cache keyed by category:symbol. */
  const instrumentCache = new Map<string, { value: Instrument; expires: number }>()
  ctx.effect(() => runtimeMonitor.start(5000), 'bybit-quant: runtime monitor')
  ctx.effect(
    () => () => {
      panelCache.clear()
      instrumentCache.clear()
    },
    'bybit-quant: cache shutdown',
  )

  logger?.info(
    `loaded v${manifest.version}: env=${settings.env}, keys=${client.hasCredentials ? 'yes' : 'no'}, ` +
      `exchangeWrites=unavailable, state=${settings.stateFile}`,
  )

  ctx.systemPrompt.section({
    name: 'tool:bybit-quant',
    order: 620,
    text: BYBIT_QUANT_SYSTEM_PROMPT_V4,
  })

  /** Resolve one mark price for a symbol. */
  async function markPrice(category: Category, symbol: string, signal?: AbortSignal): Promise<number> {
    const ticker = await client.ticker({ category, symbol, signal })
    return ticker.last
  }

  /** Cached instrument metadata (quantity step, minimums). */
  async function instrumentFor(category: Category, symbol: string, signal?: AbortSignal): Promise<Instrument> {
    const key = `${category}:${symbol}`
    const cached = instrumentCache.get(key)
    if (cached !== undefined && cached.expires > Date.now()) return cached.value
    const value = await client.instrument({ category, symbol, signal })
    instrumentCache.set(key, { value, expires: Date.now() + 10 * 60_000 })
    return value
  }

  /** Marks for every open paper position, best effort. */
  async function paperMarks(): Promise<Record<string, number>> {
    const positions = Object.values(store.get().paper.positions)
    if (positions.length === 0) return {}
    const results = await Promise.allSettled(
      positions.map((position) =>
        client.ticker({ category: normalizeCategory(position.category), symbol: position.symbol }),
      ),
    )
    /** @type {Record<string, number>} */
    const marks: Record<string, number> = {}
    results.forEach((result, index) => {
      if (result.status !== 'fulfilled') return
      const position = positions[index]
      if (position === undefined) return
      marks[positionKey(position.category, position.symbol)] = result.value.last
    })
    return marks
  }

  /** The current paper book, marked to live prices where available. */
  async function statusOfPaper() {
    return paperStatus(store.get(), await paperMarks())
  }

  /** Symbols the user watches; the configured default applies until they set one. */
  function watchlist() {
    const stored = store.get().watchlist
    const list = Array.isArray(stored) ? stored.filter((symbol) => typeof symbol === 'string' && symbol !== '') : []
    return list.length > 0 ? list : settings.aiSymbols
  }

  /** Configured and saved allow-lists can only narrow; disjoint bounds match nothing. */
  function candidateAllowlist(): string[] | undefined {
    const configured = settings.aiSymbols
    const saved = store.get().watchlist?.filter((symbol) => typeof symbol === 'string' && symbol !== '') ?? []
    if (configured.length === 0) return saved.length > 0 ? saved : undefined
    if (saved.length === 0) return configured
    return configured.filter((symbol) => saved.includes(symbol))
  }

  /** Refresh a full category catalogue and ticker snapshot before AI research or directional decisions. */
  async function getAiUniverse(category: Category, signal?: AbortSignal): Promise<AiUniverse> {
    return aiUniverse.get(category, candidateAllowlist(), signal)
  }

  const researchMarket = {
    client: researchClient,
    universe: (category: Category, signal: AbortSignal) => researchUniverse.get(category, candidateAllowlist(), signal),
  }

  /** Read one registry-owned synthetic fixture; never falls back to Bybit. */
  async function getPaperFixture(signal?: AbortSignal): Promise<PaperFixtureSnapshot> {
    if (settings.aiBackgroundEnvironment !== 'internal_paper') throw new Error('internal paper fixture is disabled')
    const result = await paper.fixture(settings.paperFixtureId, signal)
    if (!result.ok) throw new Error(`paper fixture unavailable: ${result.code}`)
    return result.data
  }

  /** Read-only panel status uses the last discovery and never starts an AI scan. */
  function aiCandidatePool() {
    const view = aiUniverse.peek(settings.defaultCategory, candidateAllowlist())
    return {
      category: settings.defaultCategory,
      status: view.status,
      observedAt: view.universe?.observedAt ?? null,
      eligibleCount: view.universe?.eligibleCount ?? 0,
      candidates: view.universe?.candidates.slice(0, 5).map((candidate) => candidate.symbol) ?? [],
    }
  }

  /** Persist a watchlist (empty clears back to the configured default). */
  function saveWatchlist(symbols: string[]): void {
    store.mutate((state) => {
      state.watchlist = symbols
      return null
    })
  }

  /** The AI track, created from the configured starting equity on first use. */
  function aiTrack(): DecisionTrack {
    const state = store.get()
    if (state.ai === undefined || state.ai?.version !== 1) {
      state.ai = createTrack(settings.aiStartEquity)
      store.mutate(() => null)
    }
    rollDay(state.ai, markedEquity(state.ai, {}).equity)
    return state.ai
  }

  /** Limits echoed to the model and the panel. */
  function aiLimits() {
    return {
      startEquityUsd: settings.aiStartEquity,
      riskPerTradePct: settings.aiRiskPerTradePct,
      maxPositionPct: settings.aiMaxPositionPct,
      maxOpenPositions: settings.aiMaxOpenPositions,
      maxDailyLossPct: settings.aiMaxDailyLossPct,
      maxDrawdownPct: settings.aiMaxDrawdownPct,
      feeBps: settings.aiFeeBps,
      symbols: settings.aiSymbols,
      watchlist: watchlist(),
      timeframes: settings.aiTimeframes,
    }
  }

  /** Journal + book view for the panel. */
  function aiSummary(marks: Record<string, number> = {}) {
    const track = store.get().ai
    if (track === undefined || track?.version !== 1) return null
    const score = scoreTrack({ track, marks: marks ?? {} })
    return {
      startEquityUsd: track.startEquity,
      equityUsd: score.book.equity,
      totalReturnPct: score.book.totalReturnPct,
      maxDrawdownPct: score.book.maxDrawdownPct,
      feesPaidUsd: score.book.feesPaidUsd,
      openPositions: score.book.positions,
      closed: score.closed,
      hitRatePct: score.hitRatePct,
      avgRMultiple: score.avgRMultiple,
      brier: score.brier,
      calibration: score.calibration,
      curve: score.curve,
      lastDecision: track.decisions.at(-1) ?? null,
      limits: aiLimits(),
    }
  }

  /** Reusable preview shape for `bybit_trade` when nothing is sent. */
  function preview(details: Record<string, unknown>) {
    return {
      sent: false,
      env: client.env,
      reason:
        'preview only: exchange writes are unavailable until the engine-owned native execution authority is connected',
      ...details,
    }
  }

  return {
    ctx,
    tool,
    engine,
    paper,
    demo,
    testnet,
    mainnet,
    settings,
    runtimeMonitor,
    client,
    store,
    panelCache,
    instrumentCache,
    logger,
    aiScheduler,
    researchTeam,
    researchMarket,
    markPrice,
    instrumentFor,
    paperMarks,
    statusOfPaper,
    watchlist,
    saveWatchlist,
    getAiUniverse,
    getPaperFixture,
    aiCandidatePool,
    aiTrack,
    aiLimits,
    aiSummary,
    preview,
  }
}

export type HostRuntime = ReturnType<typeof createHostRuntime>
