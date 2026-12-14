import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import type { createDshApiClient } from '@bybit-quant/quant-api-client'
import { createResearchStore } from '../dist/lib/research-team-store.js'
import { freezeResearch } from '../dist/lib/research-thesis-challenge.js'
import {
  RESEARCH_ROLES,
  record,
  validateProposal,
  type AnalystReport,
  type ResearchSnapshot,
} from '../dist/lib/research-team-contract.js'

type Route = (request: Request) => Response | Promise<Response>

/** Normal apply-registered routes and generated SDK; all records and market facts are synthetic. */
export async function checkResearchDecisionProjection(
  api: ReturnType<typeof createDshApiClient>,
  routes: ReadonlyMap<string, Route>,
  directory: string,
  origin: string,
): Promise<void> {
  const store = createResearchStore(directory)
  const files = new Map<string, Buffer>()
  const now = Date.now()
  const request = { symbol: 'BTCUSDT', category: 'linear' } as const
  function evidence(time: number) {
    const snapshot: ResearchSnapshot = {
      ...request,
      dataTimestamp: time,
      referencePrice: 100,
      maximumExposure: 0.2,
      maximumLossFraction: 0.02,
      strategyIds: ['sma_cross'],
      facts: {
        market: { venue: 'bybit_testnet', price: 100, priceObservedAt: time },
        technical: {},
        sentiment: {},
        strategy: {},
        risk: {},
      },
    }
    const reports: AnalystReport[] = RESEARCH_ROLES.map((role) => ({
      role,
      stance: 'neutral',
      summary: 'Synthetic public input assessment',
      limitations: [],
      evidence_refs: ['market', 'technical', 'sentiment', 'strategy', 'risk'],
    }))
    const proposal = validateProposal(
      {
        market_regime: 'trend_up',
        direction: 'long',
        strategy_id: 'sma_cross',
        target_exposure: 0.1,
        confidence: 0.5,
        entry_conditions: ['Closed bar'],
        exit_conditions: ['Reversal'],
        stop_loss: 95,
        take_profit: 105,
        risk_summary: 'Synthetic bounded risk',
        reasoning_summary: 'Synthetic frozen long draft',
      },
      snapshot,
      time,
    )
    return { snapshot, reports, proposal, frozen_research: freezeResearch(snapshot, reports, proposal, time) }
  }
  const current = evidence(now)
  function save(phase: 'terminal' | 'started' | 'provisional', id: string, value: Record<string, unknown>) {
    store.append(id, phase, { ...value, jobId: id })
    const path = join(directory, `${id}.${phase}.json`)
    files.set(path, readFileSync(path))
  }
  async function panel(id: string) {
    const route = routes.get('/api/bybit-quant/research-team')
    assert.ok(route)
    const response = await route(new Request(`${origin}/api/bybit-quant/research-team?job=${id}`))
    return { status: response.status, body: record(await response.json()) }
  }
  async function noDecision(id: string, expectedStatus = 409) {
    store.remember(id)
    const explicit = await api.decisions({ source: 'research_team', job_id: id })
    assert.ok(!explicit.ok && explicit.status === expectedStatus, 'explicit unfinished research is not a decision')
    assert.equal(explicit.code, expectedStatus === 409 ? 'conflict' : 'unavailable')
    const route = routes.get('/api/v1/decisions')
    assert.ok(route)
    const response = await route(new Request(`${origin}/api/v1/decisions?source=research_team&job_id=${id}`))
    assert.equal(response.status, expectedStatus)
    assert.deepEqual(await response.json(), { code: expectedStatus === 409 ? 'not_ready' : 'unavailable' })
    const latest = await api.decisions({ source: 'research_team' })
    if (expectedStatus === 409) {
      assert.ok(latest.ok && latest.data.source === 'research_team')
      assert.equal(latest.data.decision, null, 'latest must not fall back to this draft or an older completed job')
    } else assert.ok(!latest.ok && latest.status === expectedStatus)
  }

  // An old completed job remains lawful historical evidence, without requiring today's challenge fields.
  const legacy = evidence(now - 3_600_000)
  const legacyId = randomUUID()
  save('terminal', legacyId, {
    ...legacy,
    frozen_research: undefined,
    request,
    state: 'completed',
    startedAt: now - 3_600_000,
    completedAt: now - 3_599_990,
  })
  store.remember(legacyId)
  for (const query of [{ source: 'research_team', job_id: legacyId }, { source: 'research_team' }] as const) {
    const result = await api.decisions(query)
    assert.ok(result.ok && result.data.source === 'research_team' && result.data.decision)
    assert.equal(result.data.decision.id, legacyId)
    assert.equal(result.data.decision.expires_at_ms, legacy.proposal.expiry)
  }

  for (const state of ['failed', 'running', 'unsealed'] as const) {
    const id = randomUUID()
    const base = { ...current, request, startedAt: now, proposal: null, reason: 'research_deadline_elapsed' }
    if (state === 'unsealed') {
      save('started', id, { request, startedAt: now })
      save('provisional', id, { frozen_research: current.frozen_research })
    } else save('terminal', id, { ...base, state })
    await noDecision(id)
    const displayed = await panel(id)
    assert.equal(displayed.status, 200)
    const job = record(displayed.body.job)
    assert.equal(job.state, state)
    assert.equal(job.proposal, null)
    assert.equal(record(job.provisional_proposal).direction, 'long')
    assert.equal(record(job.provisional_proposal).expiry, current.proposal.expiry)
    assert.ok(Array.isArray(job.roles))
    assert.equal(job.roles.map(record).find((role) => role.role === 'portfolio')?.phase, 'complete')
  }

  for (const state of ['failed', 'completed'] as const) {
    for (const proposal of [undefined, null]) {
      const id = randomUUID()
      save('terminal', id, { state, request, proposal })
      await noDecision(id)
      const displayed = await panel(id)
      assert.equal(displayed.status, 200)
      assert.equal(record(displayed.body.job).proposal, null)
      assert.equal(record(displayed.body.job).provisional_proposal, null)
    }
  }
  const completedId = randomUUID()
  save('terminal', completedId, { ...current, state: 'completed', request, startedAt: now })
  store.remember(completedId)
  const completed = await api.decisions({ source: 'research_team', job_id: completedId })
  assert.ok(completed.ok && completed.data.source === 'research_team')
  assert.equal(completed.data.decision?.direction, 'long')
  const latestCompleted = await api.decisions({ source: 'research_team' })
  assert.ok(latestCompleted.ok && latestCompleted.data.source === 'research_team')
  assert.equal(latestCompleted.data.decision?.id, completedId)
  assert.equal(record((await panel(completedId)).body.job).provisional_proposal, null)

  const missingBoundFinal = randomUUID()
  save('terminal', missingBoundFinal, { ...current, state: 'completed', request, proposal: null })
  await noDecision(missingBoundFinal, 503)
  assert.equal((await panel(missingBoundFinal)).status, 503, 'a terminal/frozen hash mismatch remains corrupt')
  const malformed = randomUUID()
  save('terminal', malformed, { state: 'completed', request, proposal: { direction: 'long' } })
  await noDecision(malformed, 503)
  assert.equal((await panel(malformed)).status, 503)
  const corrupt = randomUUID()
  save('terminal', corrupt, { state: 'completed', request, proposal: current.proposal })
  const corruptPath = join(directory, `${corrupt}.terminal.json`)
  writeFileSync(corruptPath, JSON.stringify({ document: '{}', sha256: '0'.repeat(64) }))
  files.set(corruptPath, readFileSync(corruptPath))
  await noDecision(corrupt, 503)
  assert.equal((await panel(corrupt)).status, 503)
  const missing = await api.decisions({ source: 'research_team', job_id: randomUUID() })
  assert.ok(!missing.ok && missing.status === 404)
  for (const [path, bytes] of files) assert.deepEqual(readFileSync(path), bytes, 'reads preserve immutable bytes')
  rmSync(join(directory, 'latest.json'))
  const empty = await api.decisions({ source: 'research_team' })
  assert.ok(empty.ok && empty.data.source === 'research_team' && empty.data.decision === null)
  console.log(
    'ok research decision projection: unfinished drafts never become decisions; legacy expiry, latest, absent final, malformed fields and immutable bytes',
  )
}
