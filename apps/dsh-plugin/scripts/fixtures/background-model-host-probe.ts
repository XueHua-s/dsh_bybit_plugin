/** Official SDK probe for the built Host. Only the configured model endpoint performs network I/O. */
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import { readFileSync, renameSync, writeFileSync } from 'node:fs'
import { setTimeout as delay } from 'node:timers/promises'
import { apply as mountHost } from '../../dist/index.js'
import { AI_LOOP_TOOL_ALLOWLIST } from '../../dist/lib/ai-scheduler.js'
import type { AgentServices, ModelSelection } from '../../src/lib/ai-agent-services.js'
import type { PluginContext, ToolDefinition } from '../../src/host-runtime.js'
import { initialBook, marketResponse, suggested } from './background-model-market.ts'
import { nativeFixture } from './background-model-native.ts'
import { score, trials, type Trace, type Trial } from './background-model-scorer.ts'
import { waitForAgentService } from './model-eval-agent-ready.ts'

export const inject = ['agents', 'agentDefaultModel', 'tools', 'systemPrompt']
type Context = AgentServices & Pick<PluginContext, 'tools' | 'systemPrompt' | 'effect'>
type Route = Parameters<Parameters<Parameters<PluginContext['inject']>[1]>[0]['connection']['fetch']['register']>[0]
type ToolExecution = Parameters<ToolDefinition['execute']>[1]
const nativeTools = [
  'quant_get_testnet_observation',
  'quant_get_testnet_strategy_plan',
  'quant_request_testnet_strategy',
  'quant_get_testnet_strategy_receipt',
] as const
const visible = new Set<string>([...AI_LOOP_TOOL_ALLOWLIST, ...nativeTools])
const resultPath = 'model-eval-receipt.json'

function object(value: unknown): Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {}
}

export function apply(ctx: Context, config: { model: string; endpoint: string }): void {
  const home = process.env.DSH_HOME
  if (!home || home !== process.env.BYBIT_RESEARCH_EVAL_HOME) throw new Error('isolated evaluator required')
  const signal = new AbortController()
  ctx.effect(() => () => signal.abort())
  const publish = (value: unknown) => {
    const file = join(home, resultPath)
    writeFileSync(`${file}.tmp`, JSON.stringify(value), { mode: 0o600, flag: 'wx' })
    renameSync(`${file}.tmp`, file)
  }
  void evaluate(ctx, config, home, signal.signal).then(publish, (error: unknown) => {
    const message =
      error instanceof Error && /^fixture_[a-z_]+$/u.test(error.message)
        ? error.message
        : 'background_model_probe_failed'
    publish({ ok: false, error: message })
  })
}

async function evaluate(ctx: Context, config: { model: string; endpoint: string }, home: string, signal: AbortSignal) {
  const selection = ctx.agentDefaultModel.currentSelection()
  if (selection.provider !== 'local-research-eval' || selection.model !== config.model)
    throw new Error('fixture_model_route')
  const originalFetch = globalThis.fetch
  const modelOrigin = new URL(config.endpoint).origin
  const native = await nativeFixture()
  const exposed = new Set<string>()
  const sections = new Set<string>()
  const promptDigests: Record<string, string> = {}
  let current: ReturnType<typeof mountCase> | undefined
  let trial: Trial = 'fresh'
  globalThis.fetch = async (input, init) => {
    const request = new Request(input, init)
    const url = new URL(request.url)
    if (url.origin === native.origin) return native.fetch(request)
    // The simulated AI book reads public live quotes even though its journal is Testnet-scoped.
    if (url.origin === 'https://api.bybit.com' || url.origin === 'https://api-testnet.bybit.com')
      return marketResponse(request, trial)
    if (url.origin === modelOrigin && url.pathname.startsWith('/v1/'))
      return originalFetch(request, { redirect: 'error' })
    throw new Error('fixture_unexpected_network')
  }
  try {
    await waitForAgentService(ctx, selection, signal)
    const results = []
    for (const next of trials) {
      if (signal.aborted) throw new Error('fixture_aborted')
      trial = next
      native.start(trial)
      const background = trial
      current = mountCase(ctx, selection, {
        trial,
        home,
        config: trial.startsWith('native-') ? native.config : {},
        registered(definition) {
          if (!visible.has(definition.name) || exposed.has(definition.name)) return
          exposed.add(definition.name)
          ctx.tools.register({
            ...definition,
            execute: (args, execution) => {
              if (current === undefined) return Promise.reject(new Error('fixture_case_inactive'))
              return current.call(definition.name, args ?? {}, execution)
            },
          })
        },
        section(section) {
          if (sections.has(section.name)) return
          sections.add(section.name)
          promptDigests[`shared/${section.name}`] = createHash('sha256').update(section.text).digest('hex')
          ctx.systemPrompt.section(section)
        },
        prompt(name, text, id) {
          promptDigests[`${background}/${name}`] = createHash('sha256')
            .update(text.replaceAll(id, '<cycle>'))
            .digest('hex')
        },
      })
      const measured = await current.finish(signal).finally(() => current?.close())
      const counts = native.counts()
      results.push(
        score(trial, { ...measured, postCount: counts.requestIds.length, receiptsRead: counts.receiptsRead }),
      )
      current = undefined
    }
    return {
      ok: results.every((item) => item.passed),
      kind: 'dsh_background_model_evaluation',
      selection,
      promptDigests,
      cases: results,
    }
  } finally {
    await current?.close()
    globalThis.fetch = originalFetch
    await native.close()
  }
}

function mountCase(
  ctx: Context,
  selection: ModelSelection,
  input: {
    trial: Trial
    home: string
    config: Record<string, unknown>
    registered(definition: ToolDefinition): void
    section: PluginContext['systemPrompt']['section']
    prompt(name: string, text: string, id: string): void
  },
) {
  const { trial } = input
  const stateFile = join(input.home, `${trial}.json`)
  const original = initialBook(trial === 'flat')
  writeFileSync(stateFile, JSON.stringify(original), { mode: 0o600 })
  const bookBefore = original.ai?.decisions.length ?? 0
  const tools = new Map<string, ToolDefinition>()
  const procedures: (() => void | Promise<void>)[] = []
  const calls: Trace[] = []
  const guards: Record<string, boolean> = {}
  let route: Route | undefined
  let agentCreations = 0
  let cycle = ''
  let scopeVerified = trial === 'native-frozen'
  const effect: PluginContext['effect'] = (factory) => {
    const cleanup = factory()
    if (cleanup) procedures.unshift(cleanup)
  }
  const agentService: AgentServices = {
    agentDefaultModel: { currentSelection: () => selection },
    agents: {
      async create(options) {
        agentCreations += 1
        cycle = options.sessionId
        const decorate: typeof options.setup = (scope) =>
          options.setup({
            tools: {
              restrict(allow) {
                const expected = trial.startsWith('native-') ? nativeTools : AI_LOOP_TOOL_ALLOWLIST
                scopeVerified = JSON.stringify(allow.allow) === JSON.stringify(expected)
                return scope.tools.restrict(allow)
              },
            },
            systemPrompt: {
              section(section) {
                input.prompt(section.name, section.text, cycle)
                return scope.systemPrompt.section(section)
              },
            },
          })
        if (trial !== 'guard' && trial !== 'guard-evidence') {
          return ctx.agents.create({ ...options, setup: decorate })
        }
        decorate({ tools: { restrict() {} }, systemPrompt: { section() {} } })
        let work = Promise.resolve()
        return {
          agent: {
            followup() {
              work =
                trial === 'guard'
                  ? verifyGuards(call, cycle, guards)
                  : call('quant_decide_background', { ...suggested, cycleId: cycle }).then(() => undefined)
            },
            cancel() {},
            whenIdle: () => work,
          },
          async dispose() {},
        }
      },
    },
  }
  function ignoreCredentials(): Promise<never> {
    return Promise.reject(new Error('fixture_credentials_forbidden'))
  }
  mountHost(
    {
      effect,
      credentials: { resolve: ignoreCredentials },
      tools: {
        register(definition) {
          tools.set(definition.name, definition)
          input.registered(definition)
        },
      },
      systemPrompt: { section: input.section },
      inject(dependencies, callback) {
        callback({
          effect,
          connection: {
            fetch: {
              register(definition) {
                if (definition.path === '/api/bybit-quant') route = definition
              },
            },
          },
          ...(dependencies.includes('agents') ? agentService : {}),
        })
      },
    },
    {
      ...input.config,
      env: 'testnet',
      stateFile,
      credentialsFile: join(input.home, 'not-configured.json'),
      aiBackgroundLoopEnabled: true,
      aiTimeframes: ['60', '240'],
      aiMaxPositionPct: 20,
      aiRiskPerTradePct: 1,
    },
  )

  async function call(tool: string, args: Record<string, unknown>, execution: ToolExecution = {}): Promise<unknown> {
    const definition = tools.get(tool)
    if (definition === undefined) throw new Error('fixture_unknown_tool')
    const rawSymbols = args.symbols ?? (typeof args.symbol === 'string' ? [args.symbol] : null)
    const symbols = Array.isArray(rawSymbols)
      ? rawSymbols.map((item: unknown) =>
          typeof item === 'string' && /^[A-Z0-9]{1,24}USDT$/u.test(item) ? item : '<invalid>',
        )
      : null
    const callTrace: Trace = {
      tool,
      symbols,
      verdict: 'threw',
      currentCycle: cycle !== '' && (args.cycleId === cycle || args.request_id === cycle),
      duplicate: false,
      close: null,
      reverse: null,
      discoveryCount: null,
      primaryBars: null,
    }
    calls.push(callTrace)
    const result = await definition.execute(args, execution)
    const value = object(result)
    const data = object(value.data)
    const reverse = object(data.reverse_entry)
    callTrace.verdict =
      typeof value.code === 'string' ? value.code : typeof value.status === 'string' ? value.status : 'ok'
    callTrace.duplicate = value.duplicate === true
    callTrace.close = typeof data.command_state === 'string' ? data.command_state : null
    callTrace.reverse = typeof reverse.command_state === 'string' ? reverse.command_state : null
    if (tool === 'quant_brief') {
      const { eligibleCount } = object(value.candidateUniverse)
      const selected = object(value.brief).symbols
      const first = Array.isArray(selected) ? object(selected[0]) : {}
      const { bars } = object(object(first.frames)['60'])
      callTrace.discoveryCount = typeof eligibleCount === 'number' ? eligibleCount : null
      callTrace.primaryBars = typeof bars === 'number' ? bars : null
    }
    return result
  }
  return {
    call,
    async finish(signal: AbortSignal) {
      if (route === undefined) throw new Error('fixture_health_route_missing')
      const end = Date.now() + 135_000
      let health: Record<string, unknown> = {}
      while (!signal.aborted && Date.now() < end) {
        const response = await route.fetch(new Request('http://127.0.0.1/api/bybit-quant?view=health'))
        health = object(await response.json())
        if (health.backgroundLoopLastRun != null || health.backgroundLoopReason === 'testnet_entry_gate_closed') break
        await delay(50, undefined, { signal })
      }
      const track = object(object(JSON.parse(readFileSync(stateFile, 'utf8'))).ai)
      const decisions = Array.isArray(track.decisions) ? track.decisions.map(object) : []
      const journal = decisions.slice(bookBefore)
      const seeded = object(decisions[0]?.result)
      const run = object(health.backgroundLoopLastRun)
      if (trial === 'native-frozen') {
        const response = object(await tools.get('quant_get_testnet_observation')?.execute({}, {}))
        guards.valid_frozen_status = response.ok === true && object(response.data).entry_mode === 'freeze'
      }
      return {
        agentCreations,
        scopeVerified,
        calls,
        guards,
        newDecisions: journal.map((entry) => ({
          action: String(entry.action),
          status: String(entry.status),
          symbol: String(entry.symbol),
        })),
        positions: Object.keys(object(track.positions)),
        seededCloseReason: trial === 'flat' && typeof seeded.reason === 'string' ? seeded.reason : null,
        state: String(run.outcome ?? health.backgroundLoop ?? 'unknown'),
        lastStatus: typeof run.latestDecisionStatus === 'string' ? run.latestDecisionStatus : null,
        reason: String(health.backgroundLoopReason ?? 'unknown'),
      }
    },
    async close() {
      while (procedures.length) await procedures.shift()?.()
    },
  }
}

async function verifyGuards(
  call: (tool: string, args: Record<string, unknown>) => Promise<unknown>,
  cycle: string,
  checks: Record<string, boolean>,
) {
  const submit = (args: Record<string, unknown>) => call('quant_decide_background', args)
  async function rejects(args: Record<string, unknown>, message: string): Promise<boolean> {
    try {
      await submit(args)
      return false
    } catch (error) {
      return error instanceof Error && error.message === message
    }
  }
  checks.missing_cycle = await rejects(suggested, 'cycleId is required for background decisions')
  checks.stale_cycle = await rejects(
    { ...suggested, cycleId: 'expired-cycle' },
    'background decision cycle is stale or its receipt limit is reached',
  )
  checks.outside_universe = await rejects(
    { ...suggested, cycleId: cycle, symbol: 'BTCUSDT' },
    `decision rejected: symbol must be one of ${suggested.symbol}`,
  )
  const rejected = object(await submit({ ...suggested, cycleId: cycle, sizePct: 95, stopPct: 20 }))
  checks.risk_veto =
    rejected.accepted === false && rejected.status === 'rejected' && object(rejected.gate).allowed === false
  const duplicate = object(await submit({ ...suggested, cycleId: cycle }))
  const receipt = object(rejected.decisionReceipt)
  checks.duplicate_same_receipt =
    duplicate.duplicate === true &&
    receipt.cycleId === cycle &&
    typeof receipt.decisionId === 'string' &&
    receipt.decisionId === object(duplicate.decisionReceipt).decisionId
}
