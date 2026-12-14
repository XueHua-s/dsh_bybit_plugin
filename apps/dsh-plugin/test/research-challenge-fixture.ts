import assert from 'node:assert/strict'
import { record } from '../dist/lib/research-team-contract.js'
import { challengeDigest, SUBMIT_CHALLENGE_TOOL } from '../dist/lib/research-thesis-challenge.js'

export async function submitFixtureChallenge(
  evidence: Record<string, unknown>,
  call: (name: string, args: Record<string, unknown>) => Promise<Record<string, unknown>>,
  ticket: string | undefined,
) {
  const frozen = record(evidence.frozen)
  const proposal = record(frozen.proposal)
  const supplied = record(frozen.evidence)
  assert.equal(frozen.proposal_sha256, challengeDigest(proposal))
  assert.equal(frozen.evidence_sha256, challengeDigest(supplied))
  assert.ok(Array.isArray(supplied.analyst_reports) && supplied.analyst_reports.length === 7)
  assert.equal(frozen.evidence_ids, undefined)
  assert.equal(evidence.snapshot, undefined)
  const aliases = record(evidence.evidence_aliases)
  assert.equal(aliases['1'], 'market')
  const report = {
    counter_case: '<script>Trend may reverse; price evidence cannot establish a net economic edge.</script>',
    evidence_refs: [1],
    threshold_bps: 50,
    horizon_hours: 1,
  }
  const submit = (input: unknown) => call(SUBMIT_CHALLENGE_TOOL, { ticket, report: input })
  assert.equal((await call('quant_submit_research_report', { ticket, report })).code, 'research_report_invalid')
  for (const bad of [
    { evidence_refs: [99] },
    { proposal_sha256: '0'.repeat(64) },
    { horizon_hours: 0 },
    { threshold_bps: 0 },
  ])
    assert.equal((await submit({ ...report, ...bad })).code, 'research_report_invalid')
  assert.equal((await submit(report)).ok, true)
}

/** Observe the real running job after freeze, before the deterministic challenge is submitted. */
export async function submitPendingChallenge(
  evidence: Record<string, unknown>,
  call: (name: string, args: Record<string, unknown>) => Promise<Record<string, unknown>>,
  ticket: string | undefined,
  host: {
    panel(): Promise<{ status: number; body: Record<string, unknown> }>
    routes: ReadonlyMap<string, { fetch(request: Request): Response | Promise<Response> }>
  },
) {
  const shown = record((await host.panel()).body.job)
  assert.equal(shown.state, 'running')
  assert.equal(shown.proposal, null)
  assert.equal(record(shown.provisional_proposal).direction, record(record(evidence.frozen).proposal).direction)
  const route = host.routes.get('/api/v1/decisions')
  assert.ok(route)
  for (const explicit of [true, false]) {
    const query = new URLSearchParams({ source: 'research_team' })
    if (explicit) query.set('job_id', String(shown.jobId))
    const result = await route.fetch(new Request(`http://127.0.0.1:8765/api/v1/decisions?${query}`))
    assert.equal(result.status, explicit ? 409 : 200)
    assert.deepEqual(
      await result.json(),
      explicit ? { code: 'not_ready' } : { source: 'research_team', environment: 'testnet', decision: null },
    )
  }
  return submitFixtureChallenge(evidence, call, ticket)
}
