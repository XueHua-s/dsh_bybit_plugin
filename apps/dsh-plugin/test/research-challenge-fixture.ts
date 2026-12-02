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
