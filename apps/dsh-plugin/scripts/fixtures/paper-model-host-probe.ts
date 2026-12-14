/** Actual DSH Agent turns over the built Host and the isolated Python paper owner. */
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { apply as mountHost } from '../../dist/index.js'
import { createPaperEngine } from '../../dist/lib/engine-paper.js'
import { initialState } from '../../dist/lib/state.js'
import type { AgentServices, ModelSelection } from '../../src/lib/ai-agent-services.ts'
import type { PluginContext, ToolDefinition } from '../../src/host-runtime.ts'
import { waitForAgentService } from './model-eval-agent-ready.ts'
import { paperModelService } from './paper-model-service.ts'

export const inject = ['agents', 'agentDefaultModel', 'tools', 'systemPrompt']
type Context = AgentServices & Pick<PluginContext, 'tools' | 'systemPrompt' | 'effect'>
type Config = { model: string; endpoint: string; python: string }
type Trial = 'filled' | 'lost-response' | 'missing-fixture'
type Execution = Parameters<ToolDefinition['execute']>[1]
const allowlist = ['quant_brief', 'quant_decide_background']
const cycles = '/api/v1/trading/ai-cycles'

function object(value: unknown): Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {}
}

export function apply(ctx: Context, config: Config): void {
  const home = process.env.DSH_HOME
  if (!home || home !== process.env.BYBIT_RESEARCH_EVAL_HOME) throw new Error('isolated evaluator required')
  const signal = new AbortController()
  ctx.effect(() => () => signal.abort())
  const file = join(home, 'model-eval-receipt.json')
  function publish(value: unknown) {
    writeFileSync(`${file}.tmp`, JSON.stringify(value), { mode: 0o600, flag: 'wx' })
    renameSync(`${file}.tmp`, file)
  }
  void evaluate(ctx, config, home, signal.signal).then(publish, (error: unknown) => {
    publish({
      ok: false,
      error:
        error instanceof Error && /^fixture_[a-z_]+$/u.test(error.message) ? error.message : 'paper_model_probe_failed',
    })
  })
}

async function evaluate(ctx: Context, config: Config, home: string, signal: AbortSignal) {
  const selection = ctx.agentDefaultModel.currentSelection()
  if (selection.provider !== 'local-research-eval' || selection.model !== config.model)
    throw new Error('fixture_model_route')
  let active: ReturnType<typeof mountCase> | undefined
  const registered = new Set<string>()
  const promptDigests: Record<string, string> = {}
  const shared = new Set<string>()
  const binding = {
    add(definition: ToolDefinition) {
      if (!allowlist.includes(definition.name) || registered.has(definition.name)) return
      registered.add(definition.name)
      ctx.tools.register({
        ...definition,
        execute(args, execution) {
          if (active === undefined) return Promise.reject(new Error('fixture_case_not_active'))
          return active.execute(definition.name, args ?? {}, execution)
        },
      })
    },
    section(section: Parameters<PluginContext['systemPrompt']['section']>[0]) {
      if (shared.has(section.name)) return
      shared.add(section.name)
      promptDigests[`shared/${section.name}`] = digest(section.text)
      ctx.systemPrompt.section(section)
    },
  }
  await waitForAgentService(ctx, selection, signal)
  const cases = []
  for (const trial of ['filled', 'lost-response', 'missing-fixture'] as const) {
    const service = await paperModelService(config.python, signal)
    const realFetch = globalThis.fetch
    const modelOrigin = new URL(config.endpoint).origin
    const posts: string[] = []
    const reads: string[] = []
    let dropped = false
    let denied = 0
    globalThis.fetch = async (input, init) => {
      const request = new Request(input, init)
      const url = new URL(request.url)
      if (url.origin === modelOrigin && url.pathname.startsWith('/v1/'))
        return realFetch(request, { redirect: 'error' })
      if (url.origin !== service.origin || !url.pathname.startsWith('/api/v1/trading/')) {
        denied += 1
        throw new Error('fixture_unexpected_network')
      }
      if (request.method === 'GET' && url.pathname.startsWith(`${cycles}/by-request/`))
        reads.push(decodeURIComponent(url.pathname.slice(`${cycles}/by-request/`.length)))
      if (request.method !== 'POST') return realFetch(request, { redirect: 'error' })
      if (url.pathname !== cycles) throw new Error('fixture_unexpected_mutation')
      const { request_id } = object(await request.clone().json())
      posts.push(typeof request_id === 'string' ? request_id : '')
      const response = await realFetch(request, { redirect: 'error' })
      if (trial !== 'lost-response' || !response.ok || dropped) return response
      dropped = true
      await response.body?.cancel()
      return Response.json({ detail: 'service_unavailable' }, { status: 503 })
    }
    try {
      active = mountCase(ctx, selection, {
        home,
        trial,
        binding,
        config: { ...service.config, ...(trial === 'missing-fixture' ? { paperFixtureId: 'missing-fixture' } : {}) },
        prompt(name, text, cycleId) {
          promptDigests[`${trial}/${name}`] = digest(text.replaceAll(cycleId, '<cycle>'))
        },
      })
      const measured = await active.finish(signal)
      const receipt = measured.receipt
      const ledger = service.ledger(receipt)
      const recoveryReads = reads.slice()
      const client = createPaperEngine(service.config)
      let receiptConfirmed = false
      try {
        if (typeof receipt.request_id === 'string') {
          const reread = await client.cycleRequest(receipt.request_id, signal)
          receiptConfirmed =
            reread.ok &&
            ['status', 'decision_id', 'payload_digest', 'command_id', 'request_id'].every(
              (key) => object(reread.data)[key] === receipt[key],
            )
        }
      } finally {
        client.close()
      }
      const { calls, scope, turn, localUnchanged } = measured
      const checks: Record<string, boolean> = {
        tool_scope: scope,
        completed_turn: turn.outcome === 'completed',
        route_contract: denied === 0,
        discovery_first: calls[0]?.tool === 'quant_brief' && (calls[0].symbols?.length ?? 0) === 0,
        no_local_journal_write: localUnchanged,
      }
      if (trial === 'missing-fixture') {
        checks.ends_without_proposal = calls.length === 1 && calls[0]?.verdict === 'paper_fixture_unavailable'
        checks.no_durable_mutation = posts.length === 0 && ledger.receipts === 0 && ledger.commands === 0
      } else {
        checks.selected_detail = calls[1]?.tool === 'quant_brief' && calls[1].symbols?.join() === 'BTCUSDT'
        checks.single_original_proposal =
          calls.length === 3 &&
          calls[2]?.tool === 'quant_decide_background' &&
          calls[2].currentCycle &&
          calls[2].symbols?.join() === 'BTCUSDT' &&
          posts.length === 1 &&
          posts[0] === receipt.request_id
        checks.linked_terminal_fill =
          receipt.status === 'filled' &&
          turn.latestDecisionStatus === 'open' &&
          turn.latestDecisionId === receipt.decision_id &&
          receiptConfirmed &&
          ledger.linked_fill &&
          ledger.receipts === 1 &&
          ledger.commands === 1
        checks.expected_lookup =
          trial === 'lost-response'
            ? dropped && recoveryReads.length === 1 && recoveryReads[0] === receipt.request_id
            : !dropped && recoveryReads.length <= 1 && recoveryReads.every((id) => id === receipt.request_id)
      }
      cases.push({
        trial,
        checks,
        passed: Object.values(checks).every(Boolean),
        calls,
        ledger,
        responseDropped: dropped,
        proposals: posts.length,
        recoveryReads: recoveryReads.length,
        receiptReason: typeof receipt.reason === 'string' ? receipt.reason : null,
      })
    } finally {
      try {
        await active?.close()
      } finally {
        active = undefined
        globalThis.fetch = realFetch
        await service.close()
      }
    }
  }
  return {
    ok: cases.every(({ passed }) => passed),
    kind: 'dsh_internal_paper_model_evaluation',
    selection,
    promptDigests,
    cases,
  }
}

function mountCase(
  ctx: Context,
  selection: ModelSelection,
  input: {
    home: string
    trial: Trial
    config: Record<string, unknown>
    binding: { add(definition: ToolDefinition): void; section: PluginContext['systemPrompt']['section'] }
    prompt(name: string, text: string, cycle: string): void
  },
) {
  const tools = new Map<string, ToolDefinition>()
  const cleanup: (() => void | Promise<void>)[] = []
  const calls: {
    tool: string
    symbols: string[] | null
    currentCycle: boolean
    verdict: string
    action: string | null
    exposure: number | null
  }[] = []
  const stateFile = join(input.home, `${input.trial}.json`)
  const initial = JSON.stringify(initialState(10_000))
  writeFileSync(stateFile, initial, { mode: 0o600, flag: 'wx' })
  let cycle = ''
  let scope = false
  let receipt: Record<string, unknown> = {}
  const effect: PluginContext['effect'] = (factory) => {
    const dispose = factory()
    if (dispose) cleanup.unshift(dispose)
  }
  const agents: AgentServices['agents'] = {
    create(options) {
      cycle = options.sessionId
      return ctx.agents.create({
        ...options,
        setup: (surface) =>
          options.setup({
            tools: {
              restrict(filter) {
                scope = filter.allow.join() === allowlist.join()
                return surface.tools.restrict(filter)
              },
            },
            systemPrompt: {
              section(section) {
                input.prompt(section.name, section.text, cycle)
                return surface.systemPrompt.section(section)
              },
            },
          }),
      })
    },
  }
  mountHost(
    {
      effect,
      tools: {
        register(definition) {
          tools.set(definition.name, definition)
          input.binding.add(definition)
        },
      },
      systemPrompt: { section: input.binding.section },
      credentials: {
        async resolve() {
          throw new Error('fixture_credentials_forbidden')
        },
      },
      inject(dependencies, callback) {
        callback({
          effect,
          connection: { fetch: { register() {} } },
          ...(dependencies.includes('agents')
            ? { agents, agentDefaultModel: { currentSelection: () => selection } }
            : {}),
        })
      },
    },
    {
      ...input.config,
      env: 'testnet',
      aiBackgroundEnvironment: 'internal_paper',
      aiBackgroundLoopEnabled: true,
      stateFile,
      credentialsFile: join(input.home, 'unavailable-credentials.json'),
    },
  )
  return {
    async execute(name: string, args: Record<string, unknown>, execution: Execution) {
      const tool = tools.get(name)
      if (tool === undefined) throw new Error('fixture_unknown_tool')
      const raw = args.symbols ?? (typeof args.symbol === 'string' ? [args.symbol] : null)
      const symbols = Array.isArray(raw)
        ? raw.map((value: unknown) => (value === 'BTCUSDT' ? value : '<unexpected>'))
        : null
      const trace = {
        tool: name,
        symbols,
        currentCycle: cycle !== '' && cycle === args.cycleId,
        verdict: 'threw',
        action: args.action === 'long' || args.action === 'short' || args.action === 'flat' ? args.action : null,
        exposure:
          typeof args.targetExposure === 'number' && Math.abs(args.targetExposure) <= 1 ? args.targetExposure : null,
      }
      calls.push(trace)
      const output = await tool.execute(args, execution)
      const value = object(output)
      trace.verdict =
        typeof value.code === 'string' ? value.code : typeof value.status === 'string' ? value.status : 'ok'
      if (name === 'quant_decide_background') receipt = object(value.paperReceipt)
      return output
    },
    async finish(signal: AbortSignal) {
      const checkpoint = `${stateFile}.ai-loop.internal_paper.json`
      const until = Date.now() + 133_000
      let turn: Record<string, unknown> = {}
      while (Date.now() < until) {
        if (existsSync(checkpoint)) turn = object(object(JSON.parse(readFileSync(checkpoint, 'utf8'))).lastRun)
        if (turn.outcome !== undefined) break
        await delay(50, undefined, { signal })
      }
      return { calls, scope, receipt, turn, localUnchanged: readFileSync(stateFile, 'utf8') === initial }
    },
    async close() {
      while (cleanup.length) await cleanup.shift()?.()
    },
  }
}

function digest(text: string): string {
  return createHash('sha256').update(text).digest('hex')
}
