import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { mkdtempSync, readFileSync, realpathSync, rmSync, statSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import { createResearchTeam } from '../dist/lib/research-team.js'
import { createResearchStore } from '../dist/lib/research-team-store.js'
import { createResearchRoleActivity, projectResearchRoleActivity } from '../dist/lib/research-role-activity.js'
import { record } from '../dist/lib/research-team-contract.js'
import type { ResearchSnapshot } from '../src/lib/research-team-contract.ts'
import type { AgentServices } from '../src/lib/ai-agent-services.ts'
import type { PluginContext } from '../src/host-runtime.ts'

const directory = realpathSync(mkdtempSync(join(tmpdir(), 'bybit-role-activity-')))
const originalDshHome = process.env.DSH_HOME
process.env.DSH_HOME = directory
const reportsDirectory = join(directory, 'research-team')
const team = createResearchTeam({ directory: reportsDirectory })
const store = createResearchStore(reportsDirectory)
const disposers: Array<() => void | Promise<void>> = []
type Web = Parameters<Parameters<PluginContext['inject']>[1]>[0]
type Route = Parameters<Web['connection']['fetch']['register']>[0]
const routes = new Map<string, Route>()
const context: PluginContext = {
  credentials: {
    async resolve() {
      assert.fail('no credential reads')
    },
  },
  systemPrompt: { section() {} },
  tools: { register() {} },
  effect(factory) {
    const dispose = factory()
    if (dispose) disposers.push(dispose)
  },
  inject(_dependencies, use) {
    use({
      effect: context.effect,
      connection: {
        fetch: {
          register(route) {
            routes.set(route.path, route)
          },
        },
      },
    })
  },
}
const originalFetch = globalThis.fetch
globalThis.fetch = async () => assert.fail('no network or model calls')
const request = { category: 'linear', symbol: 'BTCUSDT' } as const
const snapshot = (): ResearchSnapshot => ({
  ...request,
  dataTimestamp: Date.now(),
  referencePrice: 50_000,
  maximumExposure: 0.5,
  maximumLossFraction: 0.01,
  strategyIds: ['fixture'],
  facts: { market: {}, technical: null, sentiment: {}, strategy: {}, risk: {} },
})
let mode: 'rejected' | 'silent' = 'rejected'
let releaseBull!: () => void
let bullGate: Promise<void>
const observed: string[] = []
const tickets = new Map<string, string>()
const invalidText = 'SYNTHETIC_REJECTED_BODY_MUST_NOT_BE_STORED'
const services: AgentServices = {
  agentDefaultModel: { currentSelection: () => ({ provider: 'fixture', model: 'local-only' }) },
  agents: {
    async create(options) {
      let role = '',
        ticket = ''
      options.setup({
        tools: { restrict() {} },
        systemPrompt: {
          section(section) {
            role = section.name.split(':').at(-1) ?? ''
            ticket = /with ticket ([a-f0-9-]+) and/u.exec(section.text)?.[1] ?? ''
          },
        },
      })
      assert.ok(role && ticket)
      assert.equal(options.agentOptions.maxTokens, 600)
      observed.push(role)
      tickets.set(role, ticket)
      let idle = Promise.resolve()
      return {
        agent: {
          followup() {
            idle = (async () => {
              if (role === 'bull') {
                await bullGate
                if (mode === 'rejected')
                  for (let n = 0; n < 2; n += 1)
                    assert.equal(
                      team.submit(ticket, {
                        stance: 'neutral',
                        summary: invalidText,
                        limitations: [],
                        evidence_refs: ['unknown'],
                      }).code,
                      'research_report_invalid',
                    )
                return
              }
              const unavailable = role === 'technical'
              const report = {
                stance: unavailable ? 'unavailable' : 'neutral',
                summary: 'Bounded fixture report.',
                limitations: unavailable ? ['Technical source unavailable.'] : [],
                evidence_refs: unavailable ? [] : [role === 'bear' ? 'market' : role],
              }
              assert.equal(team.submit(ticket, report).ok, true)
              assert.equal(team.submit(ticket, report).code, 'research_ticket_inactive')
            })()
          },
          whenIdle: () => idle,
          cancel() {},
        },
        async dispose() {},
      }
    },
  },
}
team.configure(services)

async function until(test: () => boolean) {
  const deadline = performance.now() + 8_000
  while (!test()) {
    assert.ok(performance.now() < deadline, 'local fixture did not settle')
    await delay(1)
  }
}
async function panel(id: string) {
  const route = routes.get('/api/bybit-quant/research-team')!
  const response = await route.fetch(new Request(`http://localhost/api/bybit-quant/research-team?job=${id}`))
  assert.equal(response.status, 200)
  return record(record(await response.json()).job)
}
function roleOf(value: unknown, role: string) {
  const roles = record(value).roles
  assert.ok(Array.isArray(roles))
  return record(roles.find((row) => record(row).role === role))
}

try {
  apply(context, {
    env: 'testnet',
    aiEnabled: false,
    stateFile: join(directory, 'state.json'),
    credentialsFile: join(directory, 'absent.json'),
    apiKeyEnv: 'BYBIT_ROLE_TEST_NO_KEY',
    apiSecretEnv: 'BYBIT_ROLE_TEST_NO_SECRET',
  })
  for (const scenario of ['rejected', 'silent'] as const) {
    mode = scenario
    observed.length = 0
    tickets.clear()
    bullGate = new Promise((resolve) => {
      releaseBull = resolve
    })
    const started = team.start(request, async () => snapshot())
    assert.ok(started.ok && started.jobId)
    const id = started.jobId
    await until(() => {
      const current = team.panelStatus(id)
      return observed.length === 6 && Array.isArray(current.reports) && current.reports.length === 5
    })
    const running = team.panelStatus(id)
    const before = JSON.stringify(running.role_activity)
    assert.equal(roleOf(running.role_activity, 'bull').state, 'running')
    assert.equal(roleOf(running.role_activity, 'risk').state, 'not_started')
    assert.equal(team.submit(randomUUID(), {}).code, 'research_ticket_inactive')
    assert.equal(team.submit(tickets.get('bull')!, {}, 'challenge').code, 'research_report_invalid')
    assert.equal(team.submitAbstention(tickets.get('bull')!, {}).code, 'research_ticket_inactive')
    assert.equal(team.submit(tickets.get('market')!, {}).code, 'research_ticket_inactive')
    assert.equal(
      JSON.stringify(team.panelStatus(id).role_activity),
      before,
      'unmatched/cross-role/replayed calls do not mutate counters',
    )
    releaseBull()
    await until(() => record(team.status(id)).state === 'failed')
    const terminal = record(team.status(id))
    assert.equal(team.submit(tickets.get('bull')!, {}).code, 'research_ticket_inactive')
    assert.deepEqual(
      record(team.status(id)).role_activity,
      terminal.role_activity,
      'late callbacks cannot change a sealed activity record',
    )
    assert.equal(terminal.reason, 'analyst_evidence_incomplete')
    assert.equal(terminal.proposal, null)
    assert.equal((terminal.reports as unknown[]).length, 5)
    assert.deepEqual(observed, ['market', 'technical', 'sentiment', 'strategy', 'bull', 'bear'])
    const roleActivity = roleOf(terminal.role_activity, 'bull')
    assert.deepEqual(roleActivity, {
      role: 'bull',
      state: 'finished',
      turns: 1,
      submissions: scenario === 'rejected' ? 2 : 0,
      accepted: 0,
      rejected: scenario === 'rejected' ? 2 : 0,
      capped: false,
    })
    const displayed = await panel(id)
    assert.equal(roleOf(displayed, 'bull').phase, 'attempted')
    for (const role of ['risk', 'portfolio']) assert.equal(roleOf(displayed, role).phase, 'not_started')
    assert.equal(record(displayed.challenge_activity).phase, 'not_started')
    assert.equal(roleOf(displayed, 'market').phase, 'complete')
    const reloaded = createResearchTeam({ directory: reportsDirectory })
    assert.deepEqual(record(reloaded.status(id)).role_activity, terminal.role_activity)
    await reloaded.close()
    const file = join(reportsDirectory, `${id}.terminal.json`)
    assert.equal(statSync(file).mode & 0o777, 0o600)
    const saved = readFileSync(file, 'utf8')
    assert.ok(!saved.includes(invalidText) && [...tickets.values()].every((ticket) => !saved.includes(ticket)))

    if (scenario === 'rejected') {
      const legacyId = randomUUID(),
        { role_activity: _activity, record_sha256: _digest, ...legacy } = terminal
      store.append(legacyId, 'terminal', { ...legacy, jobId: legacyId })
      const old = await panel(legacyId)
      assert.equal(roleOf(old, 'bull').phase, 'unknown')
      assert.equal(roleOf(old, 'risk').phase, 'unknown')
      assert.equal(roleOf(old, 'market').phase, 'complete', 'existing accepted report stays readable')
      assert.equal(roleOf(old, 'market').activity, null)
      assert.equal(old.challenge_activity, null)
      for (const claimedRole of ['bull', 'portfolio', 'challenge']) {
        const forgedId = randomUUID()
        const claim = structuredClone(terminal.role_activity)
        Object.assign(roleOf(claim, claimedRole), {
          state: 'finished',
          turns: 1,
          submissions: 1,
          accepted: 1,
          rejected: 0,
          capped: false,
        })
        store.append(forgedId, 'terminal', { ...legacy, jobId: forgedId, role_activity: claim })
        const projected = await panel(forgedId)
        if (claimedRole === 'challenge') assert.equal(projected.challenge_activity, null)
        else {
          assert.equal(
            roleOf(projected, claimedRole).phase,
            'unknown',
            'RST-04: terminal counters cannot substitute for a published accepted report',
          )
          assert.equal(roleOf(projected, claimedRole).activity, null)
        }
      }
      const contradiction = structuredClone(terminal.role_activity)
      Object.assign(roleOf(contradiction, 'market'), {
        state: 'not_started',
        turns: 0,
        submissions: 0,
        accepted: 0,
        rejected: 0,
        capped: false,
      })
      const contradictoryId = randomUUID()
      store.append(contradictoryId, 'terminal', { ...legacy, jobId: contradictoryId, role_activity: contradiction })
      const knownReport = roleOf(await panel(contradictoryId), 'market')
      assert.equal(knownReport.phase, 'complete', 'published old report remains the acceptance evidence')
      assert.ok(knownReport.report !== null)
      assert.equal(knownReport.activity, null, 'contradictory counters are discarded independently of the report')
      const unsealedId = randomUUID()
      store.append(unsealedId, 'started', {
        jobId: unsealedId,
        request,
        startedAt: Date.now(),
        role_activity: terminal.role_activity,
      })
      assert.equal(roleOf(await panel(unsealedId), 'bull').phase, 'unknown', 'a crash does not prove terminal history')
    }
  }

  const publishing = createResearchTeam({ directory: join(directory, 'pending-publication') })
  let releaseCleanup!: () => void
  const cleanupGate = new Promise<void>((resolve) => {
    releaseCleanup = resolve
  })
  publishing.configure({
    agentDefaultModel: services.agentDefaultModel,
    agents: {
      async create(options: Parameters<AgentServices['agents']['create']>[0]) {
        let role = '',
          ticket = ''
        options.setup({
          tools: { restrict() {} },
          systemPrompt: {
            section(section) {
              role = section.name.split(':').at(-1) ?? ''
              ticket = /with ticket ([a-f0-9-]+) and/u.exec(section.text)?.[1] ?? ''
            },
          },
        })
        let idle = Promise.resolve()
        return {
          agent: {
            followup() {
              idle = Promise.resolve().then(() => {
                const unavailable = role === 'technical'
                assert.equal(
                  publishing.submit(ticket, {
                    stance: unavailable ? 'unavailable' : 'neutral',
                    summary: 'Local pending publication.',
                    limitations: unavailable ? ['Technical source missing.'] : [],
                    evidence_refs: unavailable ? [] : [role],
                  }).ok,
                  true,
                )
              })
            },
            whenIdle: () => idle,
            cancel() {},
          },
          async dispose() {
            await cleanupGate
          },
        }
      },
    },
  })
  try {
    const started = publishing.start(request, async () => snapshot())
    assert.ok(started.ok && started.jobId)
    const id = started.jobId
    await until(() => {
      const activity = record(publishing.panelStatus(id).role_activity).roles
      return Array.isArray(activity) && activity.map(record).filter((row) => row.accepted === 1).length === 3
    })
    const pending = publishing.panelStatus(id)
    assert.deepEqual(pending.reports, [])
    const progress = projectResearchRoleActivity(pending.role_activity, 'running', new Set())
    for (const role of ['market', 'technical', 'sentiment'])
      assert.equal(
        progress?.find((row) => row.role === role)?.phase,
        'running',
        'an accepted submit still awaits publication',
      )
    const closed = publishing.close()
    releaseCleanup()
    await closed
    const interrupted = record(publishing.status(id))
    assert.equal(interrupted.state, 'failed')
    assert.equal(interrupted.reason, 'research_interrupted')
    const copyId = randomUUID()
    store.append(copyId, 'terminal', { ...interrupted, jobId: copyId })
    const final = await panel(copyId)
    for (const role of ['market', 'technical', 'sentiment']) {
      assert.equal(roleOf(final, role).phase, 'unknown')
      assert.equal(roleOf(final, role).activity, null)
    }
  } finally {
    releaseCleanup()
    await publishing.close()
  }

  const createFailure = createResearchTeam({ directory: join(directory, 'creation-failure') })
  createFailure.configure({
    agentDefaultModel: services.agentDefaultModel,
    agents: {
      async create() {
        throw new Error(invalidText)
      },
    },
  })
  try {
    const started = createFailure.start(request, async () => snapshot())
    assert.ok(started.ok && started.jobId)
    const id = started.jobId
    await until(() => record(createFailure.status(id)).state === 'failed')
    const failed = record(createFailure.status(id))
    assert.equal(failed.reason, 'analyst_evidence_incomplete')
    for (const role of ['market', 'technical', 'sentiment']) {
      const activityRow = roleOf(failed.role_activity, role)
      assert.equal(activityRow.state, 'finished')
      assert.equal(activityRow.turns, 0, 'role entry is not proof of a model turn request')
      assert.equal(activityRow.submissions, 0)
    }
    assert.equal(roleOf(failed.role_activity, 'risk').state, 'not_started')
    assert.ok(!JSON.stringify(failed.role_activity).includes(invalidText))
  } finally {
    await createFailure.close()
  }

  const activity = createResearchRoleActivity(),
    recorder = activity.role('bull')
  recorder.turn()
  for (let n = 0; n < 260; n += 1) recorder.submission(false)
  recorder.submission(true)
  recorder.finish()
  const fixed = activity.snapshot()
  assert.equal(roleOf(fixed, 'bull').submissions, 255)
  assert.equal(roleOf(fixed, 'bull').rejected, 255)
  assert.equal(roleOf(fixed, 'bull').accepted, 1)
  assert.equal(roleOf(fixed, 'bull').capped, true)
  assert.equal(
    projectResearchRoleActivity(fixed, 'failed', new Set(['bull']))?.find((row) => row.role === 'bull')?.phase,
    'complete',
  )
  recorder.turn()
  recorder.submission(false)
  assert.deepEqual(activity.snapshot(), fixed, 'finished observations cannot be mutated by late calls')
  for (const edit of [
    (x: Record<string, unknown>) => {
      x.version = 'unknown'
    },
    (x: Record<string, unknown>) => {
      x.illicit = 'never project'
    },
    (x: Record<string, unknown>) => {
      roleOf(x, 'bull').submissions = 256
    },
    (x: Record<string, unknown>) => {
      roleOf(x, 'bull').accepted = 2
    },
    (x: Record<string, unknown>) => {
      roleOf(x, 'bull').extra = invalidText
    },
    (x: Record<string, unknown>) => {
      roleOf(x, 'risk').accepted = 1
    },
    (x: Record<string, unknown>) => {
      roleOf(x, 'bull').state = { toString: () => 'finished' }
    },
  ]) {
    const changed = structuredClone(fixed)
    edit(changed)
    assert.equal(projectResearchRoleActivity(changed, 'failed', new Set()), undefined)
  }
  assert.equal(projectResearchRoleActivity(fixed, 'unsealed', new Set()), undefined)
  assert.equal(projectResearchRoleActivity(undefined, 'failed', new Set()), undefined)
  console.log(
    'ok role activity: actual rejected/silent attempts vs never-started roles, unchanged guards, restart and Host projection, legacy/crash unknown, bounded private counters',
  )
} finally {
  releaseBull?.()
  await team.close()
  for (const dispose of disposers.toReversed()) await dispose()
  globalThis.fetch = originalFetch
  if (originalDshHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = originalDshHome
  rmSync(directory, { recursive: true, force: true })
}
