import { checkAiResearchToolContracts } from './ai-research-tool-contracts.ts'
import assert from 'node:assert/strict'
import { checkRepositoryPanel } from './repository-panel.ts'
import { withDirectReferenceFiles } from './research-reference-fixture-scope.ts'
import { checkRepositoryReferences } from './repository-reference.ts'
import { randomUUID } from 'node:crypto'
import { readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { agentTelemetryPort } from '../dist/lib/agent-telemetry.js'
import { createResearchTeam } from '../dist/lib/research-team.js'
import {
  RESEARCH_ROLES,
  record,
  SUBMIT_RESEARCH_TOOL,
  type ResearchSnapshot,
} from '../dist/lib/research-team-contract.js'
import {
  active,
  agentErrors,
  agentsObserved,
  broker,
  credentialReads,
  directory,
  fetchErrors,
  holdMarket,
  injectedText,
  longProposal,
  model,
  mount,
  networkRequests,
  omitAgentReceipt,
  originalFetch,
  peak,
  request,
  resumeMarket,
  setCoreUnavailable,
  setStrategyEndpointUnavailable,
  socialInstruction,
  sourceInstruction,
  startTool,
  statusTool,
  submittedTickets,
  waitForTerminal,
} from './research-team-fixture.ts'
import { checkScheduledResearch } from './research-team-scheduled.ts'

const delivered: string[] = []
const collector = createServer((request, response) => {
  let body = ''
  request.setEncoding('utf8').on('data', (chunk) => {
    body += String(chunk)
  })
  request.on('end', () => {
    if (
      request.method !== 'POST' ||
      request.url !== '/v1/metrics' ||
      request.headers['content-type'] !== 'application/json'
    ) {
      response.writeHead(400).end()
      return
    }
    delivered.push(body)
    response.writeHead(200).end('{}')
  })
})
await new Promise<void>((resolve) => {
  collector.listen(0, '127.0.0.1', resolve)
})
const collectorAddress = collector.address()
assert.ok(collectorAddress && typeof collectorAddress !== 'string')
assert.throws(() => agentTelemetryPort('http://localhost'), /telemetryPort must be an integer/u)

function activeMetric(batch: string, name: string, attribute: string, value: string): boolean {
  const resources = record(JSON.parse(batch)).resourceMetrics
  assert.ok(Array.isArray(resources))
  const scopes = record(resources[0]).scopeMetrics
  assert.ok(Array.isArray(scopes))
  const metrics = record(scopes[0]).metrics
  assert.ok(Array.isArray(metrics))
  const metric = metrics.map(record).find((entry) => entry.name === `bybit_quant.agent.${name}`)
  const points = record(metric?.gauge).dataPoints
  assert.ok(Array.isArray(points))
  return points
    .map(record)
    .some(
      (point) =>
        point.asInt === '1' &&
        Array.isArray(point.attributes) &&
        point.attributes.map(record).some((item) => item.key === attribute && record(item.value).stringValue === value),
    )
}

const host = mount({ telemetryPort: collectorAddress.port })
try {
  await checkRepositoryPanel()
  await checkRepositoryReferences()
  assert.equal((await host.call(startTool, { ...request, illicit: true })).code, 'invalid_research_arguments')
  assert.equal(
    (await host.call(SUBMIT_RESEARCH_TOOL, { ticket: randomUUID(), report: longProposal })).code,
    'research_ticket_inactive',
  )
  assert.equal(networkRequests.length, 0)
  assert.deepEqual(await host.panel(), { status: 200, body: { ok: true, environment: 'testnet', job: null } })
  assert.equal((await host.panel('?job=../credentials.json')).status, 422)
  assert.equal((await host.panel(`?job=${randomUUID()}`)).status, 404)
  holdMarket()
  const started = await host.call(startTool, request)
  assert.equal(started.state, 'running')
  assert.deepEqual(started.model, model)
  assert.equal((await host.call(startTool, request)).code, 'research_team_busy')
  for (let attempt = 0; attempt < 100 && (agentsObserved.length < 3 || active > 1); attempt += 1) await delay(5)
  const running = record((await host.panel()).body.job)
  assert.equal(running.jobId, started.jobId)
  assert.equal(running.state, 'running')
  assert.equal(running.proposal, null)
  assert.equal(running.provisional_proposal, null)
  assert.ok(Array.isArray(running.roles))
  assert.equal(running.roles.map(record).find((role) => role.role === 'market')?.phase, 'running')
  assert.equal(running.roles.map(record).find((role) => role.role === 'technical')?.phase, 'complete')
  assert.equal(record(running.roles.map(record).find((role) => role.role === 'market')?.activity).turns, 1)
  const telemetryDeadline = performance.now() + 8_000
  while (!delivered.some((batch) => activeMetric(batch, 'research.state', 'state', 'running'))) {
    assert.ok(performance.now() < telemetryDeadline, 'running Agent status did not reach the collector')
    await delay(25)
  }
  resumeMarket()
  const completed = await waitForTerminal(host.call, started.jobId)
  assert.deepEqual(agentErrors, [])
  assert.deepEqual(fetchErrors, [])
  assert.equal(completed.state, 'completed', JSON.stringify({ reason: completed.reason, roles: agentsObserved }))
  assert.equal(completed.purpose, 'research_only')
  assert.equal(completed.prompt_version, 'research-team-v4')
  const activity = record(completed.role_activity)
  assert.equal(activity.version, 'research-role-activity-v1')
  assert.ok(Array.isArray(activity.roles) && activity.roles.length === 9)
  assert.ok(activity.roles.map(record).every((role) => role.state === 'finished' && role.accepted === 1))
  assert.deepEqual(completed.model, model)
  assert.deepEqual(
    agentsObserved.map((agent) => agent.role),
    [...RESEARCH_ROLES, 'portfolio', 'challenge'],
  )
  assert.equal(new Set(agentsObserved.map((agent) => agent.session)).size, 9)
  assert.equal(peak, 3)
  assert.equal(active, 0)
  const { instrument_id, data_timestamp, expiry, ...proposal } = record(completed.proposal)
  assert.equal(instrument_id, 'linear:BTCUSDT')
  assert.equal(data_timestamp, record(completed.snapshot).dataTimestamp)
  assert.equal(expiry, Number(data_timestamp) + 300000)
  assert.deepEqual(proposal, longProposal)
  const displayed = record((await host.panel()).body.job)
  assert.equal(displayed.state, 'completed')
  assert.deepEqual(displayed.model, { provider: model.provider, model: model.model })
  assert.ok(Array.isArray(displayed.roles) && displayed.roles.map(record).every((role) => role.phase === 'complete'))
  assert.equal(record(displayed.proposal).reasoning_summary, longProposal.reasoning_summary)
  assert.equal(displayed.provisional_proposal, null)
  assert.ok(!Object.hasOwn(displayed, 'snapshot'))
  const serialized = JSON.stringify(displayed)
  assert.ok(
    !serialized.includes(socialInstruction) && [...submittedTickets].every((ticket) => !serialized.includes(ticket)),
  )
  const latestPath = join(directory, 'research-team', 'latest.json')
  assert.equal(statSync(latestPath).mode & 0o777, 0o600)
  const terminal = join(directory, 'research-team', `${started.jobId}.terminal.json`)
  assert.equal(statSync(terminal).mode & 0o777, 0o600)
  const saved = readFileSync(terminal, 'utf8')
  assert.ok([...submittedTickets].every((ticket) => !saved.includes(ticket)))
  assert.ok(saved.includes(socialInstruction))
  assert.ok(!saved.includes('unneeded'))
  assert.ok(saved.includes('digest_mismatch'))
  assert.ok(!saved.includes(sourceInstruction))
  assert.equal(
    networkRequests.some((value) => value.endsWith('/LICENSE')),
    false,
  )
  const lookup = await withDirectReferenceFiles(
    ['/microsoft/qlib/54355232463878d2eebb91fe0ee5fa7fa1f5976c/LICENSE'],
    () => host.call('quant_get_research_reference', { id: 'qlib' }),
  )
  assert.equal(networkRequests.filter((value) => value.endsWith('/LICENSE')).length, 1)
  assert.equal(lookup.purpose, 'research_only')
  assert.equal(record(lookup.reference).verification, 'digest_mismatch')
  const beforeRejectedLookup = networkRequests.length
  assert.equal(
    (await host.call('quant_get_research_reference', { id: 'qlib', path: '/README.md' })).code,
    'invalid_research_reference',
  )
  assert.equal(
    (await host.call('quant_get_research_reference', { id: 'https://invalid.example' })).code,
    'invalid_research_reference',
  )
  assert.equal(networkRequests.length, beforeRejectedLookup)
  const direct = await host.call('quant_analyze_sentiment', request)
  assert.equal(direct.purpose, 'research_only')
  assert.equal(direct.fundingRatePct, 0.01)
  assert.equal(record(record(direct.evidence).news).status, 'available')
  assert.equal(
    (await host.call('quant_analyze_sentiment', { ...request, url: 'https://invalid.example' })).code,
    'invalid_research_arguments',
  )
  console.log('ok built Host runs nine restricted Testnet research turns and seals validated evidence')

  const beforeReload = delivered.length
  const reloaded = mount({ env: 'demo', telemetryPort: collectorAddress.port })
  try {
    assert.deepEqual(await reloaded.call(statusTool, { jobId: started.jobId }), completed)
    assert.equal((await reloaded.panel()).status, 403)
    assert.equal((await reloaded.call(startTool, request)).code, 'research_role_unavailable')
    assert.equal((await reloaded.call('quant_analyze_sentiment', request)).code, 'research_role_unavailable')
    assert.equal(
      (await reloaded.call('quant_get_research_reference', { id: 'qlib' })).code,
      'research_role_unavailable',
    )
  } finally {
    await reloaded.dispose()
  }
  assert.ok(
    delivered
      .slice(beforeReload)
      .some((batch) => activeMetric(batch, 'research.state', 'state', 'environment_rejected')),
  )
  await checkAiResearchToolContracts(
    host,
    completed,
    join(directory, 'research-team'),
    () => networkRequests.length,
    originalFetch,
  )

  const beforeDisable = delivered.length
  const restored = mount({ aiEnabled: false, telemetryPort: collectorAddress.port })
  try {
    assert.deepEqual(record((await restored.panel()).body.job), displayed)
    writeFileSync(latestPath, 'malformed')
    assert.equal((await restored.panel()).status, 503)
    assert.deepEqual(record((await restored.panel(`?job=${String(started.jobId)}`)).body.job), displayed)
  } finally {
    await restored.dispose()
  }
  assert.ok(delivered.slice(beforeDisable).some((batch) => activeMetric(batch, 'research.state', 'state', 'disabled')))

  setCoreUnavailable(true)
  model.model = 'replacement-profile-model'
  const flatStart = await host.call(startTool, request)
  const flat = await waitForTerminal(host.call, flatStart.jobId)
  assert.deepEqual(flat.model, model)
  assert.equal(record(flat.proposal).direction, 'flat')
  console.log(
    'ok completed records reload and new jobs read the selected model and abstain on unavailable core evidence',
  )

  setCoreUnavailable(false)
  setStrategyEndpointUnavailable(true)
  const externalOnlyStart = await host.call(startTool, request)
  const externalOnly = await waitForTerminal(host.call, externalOnlyStart.jobId)
  const externalOnlySnapshot = record(externalOnly.snapshot)
  assert.deepEqual(externalOnlySnapshot.strategyIds, [])
  assert.equal(record(externalOnly.proposal).direction, 'flat')
  const sourceStatus = record(record(externalOnlySnapshot.facts).strategy)
  assert.equal(sourceStatus.snapshot_status, 'unavailable')
  assert.ok(Array.isArray(sourceStatus.repositoryCoverage) && sourceStatus.repositoryCoverage.length === 4)
  setStrategyEndpointUnavailable(false)
  console.log(
    'ok external repository evidence cannot authorize a directional proposal when the local strategy engine is unavailable',
  )

  await checkScheduledResearch()

  omitAgentReceipt()
  const priorTurns = agentsObserved.length
  const incomplete = await host.call(startTool, request)
  const failed = await waitForTerminal(host.call, incomplete.jobId)
  assert.equal(failed.state, 'failed')
  assert.equal(failed.reason, 'analyst_evidence_incomplete')
  assert.equal(failed.proposal, null)
  const failedPanel = record((await host.panel()).body.job)
  assert.equal(failedPanel.jobId, incomplete.jobId)
  assert.equal(failedPanel.reason, 'analyst_evidence_incomplete')
  assert.equal(failedPanel.proposal, null)
  const failedRoles = failedPanel.roles
  assert.ok(Array.isArray(failedRoles))
  assert.equal(failedRoles.map(record).find((role) => role.role === 'technical')?.phase, 'attempted')
  assert.equal(failedRoles.map(record).find((role) => role.role === 'risk')?.phase, 'not_started')
  assert.deepEqual(
    agentsObserved.slice(priorTurns).map((agent) => agent.role),
    ['market', 'technical', 'sentiment'],
  )
  assert.equal(
    (await host.call(SUBMIT_RESEARCH_TOOL, { ticket: [...submittedTickets].at(-1), report: longProposal })).code,
    'research_ticket_inactive',
  )
  assert.deepEqual(agentErrors, [])
  assert.deepEqual(fetchErrors, [])
  assert.equal(credentialReads, 0)
  console.log('ok a missing specialist receipt prevents a portfolio turn and retires all tickets')

  const stale: ResearchSnapshot = {
    ...request,
    dataTimestamp: Date.now() - 300001,
    referencePrice: 70000,
    maximumExposure: 0.5,
    maximumLossFraction: 0.01,
    strategyIds: [],
    facts: { market: null, strategy: null, sentiment: null, technical: null, risk: null },
  }
  const team = createResearchTeam({ directory: join(directory, 'timeout'), deadlineMs: 20 })
  team.configure({
    agents: {
      async create() {
        assert.fail('unexpected Agent creation')
      },
    },
    agentDefaultModel: { currentSelection: () => model },
  })
  const staleJob = team.start(request, async () => stale)
  assert.ok(staleJob.ok && staleJob.jobId)
  await delay(10)
  assert.equal(record(team.status(staleJob.jobId)).reason, 'source_unavailable')
  const pending = team.start(request, () => new Promise(() => {}))
  assert.ok(pending.ok && pending.jobId)
  await delay(60)
  assert.equal(record(team.status(pending.jobId)).reason, 'research_deadline_elapsed')
  const unloading = team.start(request, () => new Promise(() => {}))
  assert.ok(unloading.ok && unloading.jobId)
  await team.close()
  assert.equal(record(team.status(unloading.jobId)).reason, 'research_interrupted')
  console.log('ok stale input, deadline and plugin shutdown seal explicit failures')
} finally {
  resumeMarket()
  try {
    await host.dispose()
  } finally {
    await new Promise<void>((resolve) => {
      collector.close(() => resolve())
    })
    globalThis.fetch = originalFetch
    await broker.close()
    rmSync(directory, { recursive: true, force: true })
  }
}
const lastBatch = delivered.at(-1)
assert.ok(lastBatch)
assert.ok(activeMetric(lastBatch, 'research.state', 'state', 'stopping'))
assert.ok(activeMetric(lastBatch, 'research.last_outcome', 'outcome', 'failed'))
assert.ok(activeMetric(lastBatch, 'background.state', 'state', 'stopping'))
for (const body of delivered) {
  assert.ok(!body.includes('BTCUSDT') && !body.includes(model.model) && !body.includes(injectedText))
  assert.ok([...submittedTickets].every((ticket) => !body.includes(ticket)))
}
console.log('ok built Host exports live Agent state and sealed failure without research content')
