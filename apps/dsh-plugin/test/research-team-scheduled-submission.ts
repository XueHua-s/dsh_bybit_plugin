import assert from 'node:assert/strict'
import { record } from '../dist/lib/research-team-contract.js'

export const FOLLOW_UP_REASON = 'Confirm whether the reported comparison persists in a later matching window.'
export const VERIFIED_IMPLICATION = 'Use the comparison to choose which matching strategy group to observe next.'

type Submit = (report: unknown) => Promise<Record<string, unknown>>

export async function checkScheduledSubmission(
  evidence: Record<string, unknown>,
  base: Record<string, unknown>,
  submit: Submit,
  submitLegacy: Submit,
): Promise<void> {
  assert.ok(Array.isArray(evidence.follow_up_options))
  const options = evidence.follow_up_options.map(record)
  const option = options.find((item) => record(item.check).kind === 'cohort_return') ?? options[0]
  assert.ok(option)
  assert.ok(Array.isArray(evidence.verified_follow_ups) && evidence.verified_follow_ups.length <= 3)
  assert.ok(!JSON.stringify(evidence.verified_follow_ups).includes(FOLLOW_UP_REASON))
  const verified = evidence.verified_follow_ups.map(record)[0]
  const verifiedOutcome = verified === undefined ? null : record(verified.result).outcome
  const relation = record(evidence.forecast_comparison).relation
  const report = {
    ...base,
    forecast_mae_relation: relation,
    follow_up_id: option.option_id,
    follow_up_reason: FOLLOW_UP_REASON,
    verified_follow_up_id: verified?.id ?? null,
    verified_follow_up_outcome: verifiedOutcome,
    verified_follow_up_implication: verified === undefined ? null : VERIFIED_IMPLICATION,
  }
  const incorrectRelation = relation === 'lower' ? 'higher' : 'lower'
  assert.equal((await submitLegacy(base)).code, 'research_report_invalid')
  for (const change of [
    { forecast_mae_relation: undefined },
    { forecast_mae_relation: incorrectRelation },
    { evidence_refs: ['market'] },
    { follow_up_id: undefined },
    { follow_up_id: options.length + 1 },
    { follow_up_id: String(option.option_id) },
    { follow_up_reason: ' ' },
    { follow_up_reason: undefined },
    { follow_up_reason: 'x'.repeat(181) },
    { verified_follow_up_id: undefined },
    { verified_follow_up_id: 99 },
    { verified_follow_up_outcome: undefined },
    { verified_follow_up_outcome: verifiedOutcome === 'met' ? 'not_met' : 'met' },
    { verified_follow_up_implication: verified === undefined ? 'Unexpected review' : null },
    { verified_follow_up_implication: undefined },
    { check: { paired_samples: 1 } },
  ]) {
    assert.equal((await submit({ ...report, ...change })).code, 'research_report_invalid')
  }
  assert.equal((await submit(report)).ok, true)
  assert.equal((await submit(report)).code, 'research_ticket_inactive')
}
