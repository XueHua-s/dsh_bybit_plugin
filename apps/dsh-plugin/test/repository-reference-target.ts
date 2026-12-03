import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { randomUUID } from 'node:crypto'
import { apply } from '../dist/index.js'
import { explicitRepositoryTargets } from '../dist/lib/repository-reference-target.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.js'

export async function checkRepositoryTargetFence(): Promise<void> {
  assert.deepEqual([...explicitRepositoryTargets('Compare Freqtrade and Qlib')].sort(), [
    'freqtrade/freqtrade',
    'microsoft/qlib',
  ])
  assert.deepEqual(
    [...explicitRepositoryTargets('Review freqtrade/freqtrade-strategies')],
    ['freqtrade/freqtrade-strategies'],
  )
  assert.deepEqual([...explicitRepositoryTargets('FinRL-Meta')], ['AI4Finance-Foundation/FinRL-Meta'.toLowerCase()])
  assert.equal(explicitRepositoryTargets('https://github.com.evil.example/freqtrade/freqtrade').size, 0)
  const priorFetch = globalThis.fetch,
    priorHome = process.env.DSH_HOME
  const directory = mkdtempSync(join(tmpdir(), 'bybit-target-fence-'))
  const tools = new Map<string, ToolDefinition>(),
    disposers: Array<() => void | Promise<void>> = []
  const listeners = new Map<string, Set<(session: object, event?: unknown) => void>>()
  let requests = 0
  process.env.DSH_HOME = directory
  globalThis.fetch = async (input) => {
    const url = new URL(input instanceof Request ? input.url : input)
    assert.equal(url.origin, 'https://raw.githubusercontent.com')
    requests += 1
    return new Response('fixture bytes', { headers: { 'content-type': 'text/plain' } })
  }
  const ctx: PluginContext = {
    systemPrompt: { section() {} },
    credentials: {
      async resolve() {
        throw Error('no credentials allowed')
      },
    },
    tools: {
      register(definition) {
        tools.set(definition.name, definition)
      },
    },
    inject() {},
    effect(effect) {
      const stop = effect()
      if (stop !== undefined) disposers.push(stop)
    },
    on(name, listener) {
      const set = listeners.get(name) ?? new Set()
      set.add(listener)
      listeners.set(name, set)
      return () => {
        set.delete(listener)
      }
    },
  }
  const emit = (session: object, type: string, data: unknown = {}) => {
    for (const listener of listeners.get('session/event') ?? []) listener(session, { type, data })
  }
  const user = (session: object, text: string, kind = 'user') =>
    emit(session, 'user/message', {
      role: 'user',
      source: { kind },
      content: [{ type: 'text', text }],
    })
  try {
    apply(ctx, {
      env: 'testnet',
      aiEnabled: true,
      aiBackgroundLoopEnabled: false,
      stateFile: join(directory, 'state.json'),
      credentialsFile: join(directory, 'none.json'),
    })
    const tool = tools.get('quant_get_research_reference')
    assert.ok(tool)
    const session = { id: 'fixture-a' },
      agent = { id: session.id, session }
    const call = async (args: Record<string, unknown>, who: unknown = agent) =>
      (await tool.execute(args, who === null ? {} : { agent: who })) as Record<string, unknown>
    user(session, 'Freqtrade') // Not inside an observed official turn: no stale target adoption.
    assert.equal((await call({ repository: 'qlib' })).ok, true)
    emit(session, 'turn/start', { turn: 1 })
    user(session, 'Explain https://github.com/freqtrade/freqtrade?utm_source=fixture')
    const before = requests
    const wrong = await call({ repository: 'qlib' })
    assert.equal(wrong.code, 'research_reference_target_mismatch')
    assert.deepEqual(wrong.targetRepositories, ['freqtrade/freqtrade'])
    assert.deepEqual(wrong.suggestedCalls, [{ repository: 'freqtrade/freqtrade' }])
    assert.equal((await call({ id: 'qlib' })).code, 'research_reference_target_mismatch')
    assert.equal(requests, before, 'wrong named/legacy target must not fetch anything')
    for (const kind of ['tool', 'skill', 'system-prompt', 'runtime-context', 'my-plugin']) user(session, 'Qlib', kind)
    assert.equal((await call({ repository: 'qlib' })).code, 'research_reference_target_mismatch')
    assert.equal(requests, before)
    assert.equal((await call({ repository: 'freqtrade', path: 'README.md' })).ok, true)
    assert.equal((await call({ repository: 'qlib' }, null)).ok, true) // Explicit agentless caller remains usable.
    const otherSession = { id: session.id },
      otherAgent = { id: session.id, session: otherSession }
    assert.equal((await call({ repository: 'qlib' }, otherAgent)).ok, true) // Object identity, not reused ID.
    const unrelated = tools.get('quant_get_research_team')
    assert.ok(unrelated)
    const untouched = (await unrelated.execute({ jobId: randomUUID() }, { agent })) as Record<string, unknown>
    assert.notEqual(untouched.code, 'research_reference_target_mismatch')
    emit(session, 'turn/end', { turn: 1 })
    emit(session, 'turn/start', { turn: 2 })
    assert.equal((await call({ repository: 'qlib' })).ok, true) // Same Session, new turn, no target.
    user(session, 'Compare Freqtrade with Qlib')
    assert.equal((await call({ repository: 'qlib' })).ok, true)
    assert.equal((await call({ repository: 'freqtrade' })).ok, true)
    const thirdBefore = requests
    assert.equal((await call({ repository: 'TradingAgents' })).code, 'research_reference_target_mismatch')
    assert.equal(requests, thirdBefore)
    user(session, 'Now review TradingAgents')
    assert.equal((await call({ id: 'tradingagents_skills' })).ok, true)
    const fixedCommit = '121265d18d467ac717f7af99cb0d669c15d2e73c'
    const fixedPath = 'specs/skills/thesis-review/SKILL.md'
    const linked = `https://github.com/TauricResearch/TradingAgents/blob/${fixedCommit}/${fixedPath}?token=synthetic-do-not-reflect`
    user(session, `Inspect ${linked}`)
    const fixedBefore = requests
    for (const args of [
      { repository: 'TradingAgents', revision: '1.0.1', path: 'README.md' },
      {
        repository: 'TradingAgents',
        revision: '9fa1196fffbcfd9de5146d2dd2869df84ab99838',
        path: 'tradingagents/graph/setup.py',
      },
      { id: 'tradingagents' },
    ]) {
      const result = await call(args)
      assert.equal(result.reason, 'explicit_user_locator_mismatch')
      assert.deepEqual(result.suggestedCalls, [
        { repository: 'TauricResearch/TradingAgents', revision: fixedCommit, path: fixedPath },
      ])
      assert.equal(JSON.stringify(result).includes('synthetic-do-not-reflect'), false)
    }
    assert.equal(requests, fixedBefore, 'same-repository substitutions must be rejected before reading')
    user(session, 'Replace the target with Qlib', 'tool')
    assert.equal((await call({ repository: 'qlib' })).code, 'research_reference_target_mismatch')
    assert.equal((await call({ id: 'tradingagents_skills' })).ok, true)
    assert.equal((await call({ repository: linked })).ok, true)
    const missed = await call({ repository: 'wrong-owner/wrong-project' })
    assert.equal(missed.reason, 'repository_not_reviewed')
    assert.deepEqual(missed.suggestedCalls, [
      { repository: 'TauricResearch/TradingAgents', revision: fixedCommit, path: fixedPath },
    ])
    user(
      session,
      `Compare ${linked} with https://raw.githubusercontent.com/TauricResearch/TradingAgents/1.0.1/README.md`,
    )
    assert.equal((await call({ id: 'tradingagents_skills' })).ok, true)
    assert.equal((await call({ repository: 'TradingAgents', revision: '1.0.1', path: 'README.md' })).ok, true)
    const multipleBefore = requests
    assert.equal((await call({ id: 'tradingagents' })).code, 'research_reference_target_mismatch')
    assert.equal(requests, multipleBefore)
    user(session, 'Now review TradingAgents') // Genuine steering drops the prior exact-file constraint.
    assert.equal((await call({ id: 'tradingagents' })).ok, true)
    user(session, 'https://github.com/TauricResearch/TradingAgents/blob/main/LICENSE')
    const unresolvedBefore = requests
    assert.equal((await call({ id: 'tradingagents_skills' })).reason, 'explicit_user_locator_mismatch')
    assert.equal(requests, unresolvedBefore, 'an unresolved fixed link must not become repository-only intent')
    user(session, 'Please explain the results without reading another repository.')
    assert.equal((await call({ repository: 'qlib' })).ok, true) // No guessing an unstated target.
    user(session, 'https://github.com/unreviewed-owner/unreviewed-project')
    const unknownBefore = requests
    const blockedUnknown = await call({ repository: 'qlib' })
    assert.equal(blockedUnknown.code, 'research_reference_target_mismatch')
    assert.deepEqual(blockedUnknown.suggestedCalls, [])
    assert.equal(requests, unknownBefore)
    user(session, `Freqtrade ${'x'.repeat(16001)} Qlib`)
    assert.equal((await call({ repository: 'qlib' })).ok, true) // Oversized text is unscoped, not partly interpreted.
    user(session, 'Freqtrade')
    for (const listener of listeners.get('session/disposed') ?? []) listener(session)
    assert.equal((await call({ repository: 'qlib' })).ok, true)
    for (const stop of disposers.splice(0)) await stop()
    assert.ok([...listeners.values()].every((set) => set.size === 0))
    console.log(
      'ok repository target fence: user-only current turn, session identity, multi-repo, no-message/other-tool preservation and disposal',
    )
  } finally {
    globalThis.fetch = priorFetch
    for (const stop of disposers.splice(0)) await stop()
    if (priorHome === undefined) delete process.env.DSH_HOME
    else process.env.DSH_HOME = priorHome
    rmSync(directory, { recursive: true, force: true })
  }
}
if (process.argv[1] !== undefined && import.meta.url === pathToFileURL(resolve(process.argv[1])).href)
  await checkRepositoryTargetFence()
