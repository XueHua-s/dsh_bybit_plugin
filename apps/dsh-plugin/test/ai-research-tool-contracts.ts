import { checkResearchInstrumentBinding } from './research-instrument-binding.ts'
/** Regression at actual registered entrypoints; all source data and state are local fixtures. */
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import type { ToolDefinition } from '../src/host-runtime.js'
import { validToolArguments } from '../dist/lib/tool-arguments.js'
import { createResearchStore } from '../dist/lib/research-team-store.js'
import { record } from '../dist/lib/research-team-contract.js'
import { assertFiniteResearchJson } from '../dist/lib/ai-research-schema.js'
import { checkedAiOutput } from '../dist/lib/ai-tool-output.js'
import { checkPaperToolContracts } from './ai-paper-tool-contracts.ts'

const owned = new Set([
  'quant_brief',
  'quant_decide',
  'quant_decide_background',
  'quant_review',
  'quant_start_research_team',
  'quant_get_research_team',
  'quant_submit_research_report',
  'quant_submit_research_abstention',
  'quant_submit_scheduled_research_review',
  'quant_submit_research_challenge',
  'quant_analyze_sentiment',
])
export function assertAiResearchOutput(tool: ToolDefinition, value: unknown): void {
  if (!owned.has(tool.name)) return
  assert.equal(validToolArguments(tool.output.schema, value), true, `${tool.name}: ${JSON.stringify(value)}`)
  assert.equal(validToolArguments(tool.output.schema, { arbitrary: true }), false, tool.name)
  assert.equal(validToolArguments(tool.output.schema, { ...record(value), undeclared: true }), false, tool.name)
}
type Host = {
  tools: Map<string, ToolDefinition>
  call(name: string, args: Record<string, unknown>): Promise<Record<string, unknown>>
  panel(query?: string): Promise<{ status: number; body: Record<string, unknown> }>
}
export async function checkAiResearchToolContracts(
  host: Host,
  completed: Record<string, unknown>,
  directory: string,
  networkCount: () => number,
  realFetch: typeof fetch,
): Promise<void> {
  const before = networkCount()
  for (const [name, args] of [
    ['quant_brief', { symbols: 'BTCUSDT' }],
    ['quant_brief', { symbols: [], extra: true }],
    ['quant_review', { decisions: '2' }],
    [
      'quant_decide',
      {
        symbol: 'BTCUSDT',
        action: 'flat',
        confidence: 0.5,
        thesis: 'x',
        invalidation: 'y',
        horizonHours: 1,
        extra: true,
      },
    ],
  ] as const)
    assert.deepEqual(await host.call(name, args), { ok: false, code: 'invalid_arguments' })
  assert.equal(networkCount(), before, 'bad AI input must perform no public request')
  const sentiment = host.tools.get('quant_analyze_sentiment')!
  // JS callers can bypass the SDK's TypeScript input signature; the real Host root fence still applies.
  const execute = sentiment.execute as (args: unknown, context: object) => Promise<unknown>
  for (const root of [null, [], 7, 'BTCUSDT']) {
    const value = await execute(root, {})
    assert.deepEqual(value, { ok: false, code: 'invalid_arguments' })
    assertAiResearchOutput(sentiment, value)
  }
  assert.equal(networkCount(), before)

  const store = createResearchStore(directory)
  assert.deepEqual(await host.call('quant_get_research_team', { jobId: randomUUID() }), {
    ok: false,
    code: 'research_job_not_found',
  })
  assert.deepEqual(await host.call('quant_get_research_team', { jobId: '../not-a-job' }), {
    ok: false,
    code: 'invalid_research_id',
  })
  const unsealedId = randomUUID()
  store.append(unsealedId, 'started', {
    jobId: unsealedId,
    request: completed.request,
    startedAt: completed.startedAt,
    purpose: 'research_only',
    model: completed.model,
  })
  const unsealed = await host.call('quant_get_research_team', { jobId: unsealedId })
  assert.equal(unsealed.state, 'unsealed')
  assert.equal(unsealed.proposal, undefined)
  assert.equal(unsealed.thesis_review, undefined)
  const legacy = structuredClone(completed)
  for (const key of [
    'ok',
    'record_sha256',
    'frozen_research',
    'thesis_challenge',
    'challenge_prompt_version',
    'role_activity',
    'thesis_review',
    'follow_up_result',
  ])
    delete legacy[key]
  legacy.jobId = randomUUID()
  const market = record(record(record(legacy.snapshot).facts).market)
  market.legacy_vendor_extension = { series: [1, null, 'untrusted old data'], flags: { available: true } }
  store.append(String(legacy.jobId), 'terminal', legacy)
  const saved = store.read(String(legacy.jobId), 'terminal')!
  const read: Record<string, unknown> = await host.call('quant_get_research_team', { jobId: legacy.jobId })
  assert.equal(read.ok, true)
  assert.deepEqual(
    read as unknown,
    { ok: true, ...saved } as unknown,
    'lawful old record and its original hash must survive unchanged',
  )
  assert.equal(read.role_activity, undefined)
  assert.equal(read.thesis_review, undefined)
  assert.deepEqual(
    record(record(record(read.snapshot).facts).market).legacy_vendor_extension,
    market.legacy_vendor_extension,
  )

  await checkResearchInstrumentBinding(host, legacy, completed, directory)

  const malformed = structuredClone(legacy)
  malformed.jobId = randomUUID()
  record(record(record(malformed.snapshot).facts).market).price = '70000'
  store.append(String(malformed.jobId), 'terminal', malformed)
  assert.deepEqual(
    await host.call('quant_get_research_team', { jobId: malformed.jobId }),
    { ok: false, code: 'research_record_unavailable' },
    'sealed bytes do not excuse a malformed known field',
  )
  const badFrame = structuredClone(legacy)
  badFrame.jobId = randomUUID()
  record(record(record(badFrame.snapshot).facts).technical).frames = { '60': { bars: '100' } }
  store.append(String(badFrame.jobId), 'terminal', badFrame)
  assert.deepEqual(
    await host.call('quant_get_research_team', { jobId: badFrame.jobId }),
    { ok: false, code: 'research_record_unavailable' },
    'runtime must validate values of SDK dynamic dictionaries',
  )
  const badTuple = structuredClone(legacy)
  badTuple.jobId = randomUUID()
  const ideas = record(record(record(badTuple.snapshot).facts).strategy).ideas
  assert.ok(Array.isArray(ideas) && ideas.length > 0)
  record(ideas[0]).features = [[2, 'reversed']]
  store.append(String(badTuple.jobId), 'terminal', badTuple)
  assert.deepEqual(
    await host.call('quant_get_research_team', { jobId: badTuple.jobId }),
    { ok: false, code: 'research_record_unavailable' },
    'runtime must validate tuple order beyond SDK homogeneous items',
  )

  const discovery = await host.call('quant_brief', {})
  assert.equal(discovery.brief, null)
  const brief = await host.call('quant_brief', { symbols: ['BTCUSDT'] })
  const symbols = record(brief.brief).symbols
  assert.ok(Array.isArray(symbols) && symbols.length === 1)
  const decision = {
    symbol: 'BTCUSDT',
    action: 'long',
    sizePct: 5,
    stopPct: 1,
    takePct: 2,
    confidence: 0.6,
    horizonHours: 2,
    thesis: 'A closed hourly trend remains consistent across the public fixture.',
    invalidation: 'The next closed bar breaks below the observed range.',
  }
  assert.equal((await host.call('quant_decide', { ...decision, sizePct: 100, stopPct: 20 })).status, 'rejected')
  const opened = await host.call('quant_decide', decision)
  assert.equal(opened.status, 'open')
  assert.equal(record(opened.position).side, 'long')
  const flat = await host.call('quant_decide', { ...decision, action: 'flat' })
  assert.equal(flat.status, 'flat')
  assert.equal(record(flat.closed).reason, 'model-flat')
  const review = await host.call('quant_review', {})
  assert.equal(record(review.scorecard).decisions, 3)
  assert.throws(
    () => checkedAiOutput('review', { ...review, scorecard: { ...record(review.scorecard), decisions: '0' } }),
    /invalid_ai_tool_output/,
  )
  assert.throws(
    () => checkedAiOutput('review', { ...review, comparison: { aiPct: 0, buyHoldPct: 0, deltaPct: 0 } }),
    /invalid_ai_tool_output/,
  )
  const shared = { valid: true }
  assert.doesNotThrow(() => assertFiniteResearchJson({ a: shared, b: shared }))
  const cyclic: Record<string, unknown> = {}
  cyclic.self = cyclic
  for (const value of [
    cyclic,
    { n: Infinity },
    { n: -0 },
    { omitted: undefined },
    new Date(),
    { [Symbol('x')]: 1 },
    Object.defineProperty({}, 'getter', {
      enumerable: true,
      get() {
        assert.fail('must not execute getter')
      },
    }),
  ])
    assert.throws(() => assertFiniteResearchJson(value), /invalid_research_extension/)
  await checkPaperToolContracts(realFetch)
  console.log(
    'ok AI/research contracts: actual reads preserve sealed legacy fields/hash, reject known-field/map/tuple corruption, root/extra inputs have no I/O, and paper branches validate',
  )
}
