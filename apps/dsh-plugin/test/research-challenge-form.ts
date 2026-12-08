import assert from 'node:assert/strict'
import {
  challengeEvidenceAliases,
  challengePromptEvidence,
  validateChallengeForm,
} from '../dist/lib/research-challenge-form.js'
import { freezeResearch } from '../dist/lib/research-thesis-challenge.js'
import { RESEARCH_ROLES, validateProposal, type ResearchSnapshot } from '../dist/lib/research-team-contract.js'

const snapshot: ResearchSnapshot = {
  symbol: 'BTCUSDT',
  category: 'linear',
  dataTimestamp: 1000,
  referencePrice: 100,
  maximumExposure: 0.2,
  maximumLossFraction: 0.02,
  strategyIds: ['sma_cross'],
  facts: { market: {}, technical: {}, sentiment: {}, strategy: {}, risk: {} },
}
const reports = RESEARCH_ROLES.map((role) => ({
  role,
  stance: 'neutral' as const,
  summary: 'Public evidence',
  limitations: [],
  evidence_refs: ['market' as const],
}))
const fields = {
  market_regime: 'trend_up',
  direction: 'long',
  strategy_id: 'sma_cross',
  target_exposure: 0.1,
  confidence: 0.5,
  entry_conditions: ['Confirm'],
  exit_conditions: ['Reverse'],
  stop_loss: 95,
  take_profit: 105,
  risk_summary: 'Bounded',
  reasoning_summary: 'Research only',
}
const frozen = freezeResearch(snapshot, reports, validateProposal(fields, snapshot, 1000), 1000)
const form = {
  counter_case: 'A reversal can reject this thesis.',
  evidence_refs: [1, 2],
  threshold_bps: 50,
  horizon_hours: 1,
}
const presented = challengePromptEvidence(frozen)
assert.deepEqual(presented.frozen.proposal, frozen.proposal)
assert.deepEqual(presented.frozen.evidence, frozen.evidence)
assert.equal(presented.frozen.proposal_sha256, frozen.proposal_sha256)
assert.equal(presented.frozen.evidence_sha256, frozen.evidence_sha256)
assert.equal('evidence_ids' in presented.frozen, false)
assert.equal(Object.keys(presented.evidence_aliases).length, frozen.evidence_ids.length)
const challenge = validateChallengeForm(form, frozen)
assert.equal(challenge.proposal_sha256, frozen.proposal_sha256)
assert.equal(challenge.evidence_sha256, frozen.evidence_sha256)
assert.deepEqual(challenge.evidence_ids, frozen.evidence_ids.slice(0, 2))
assert.equal(challenge.criterion.metric, 'price_return_bps')
assert.equal(challenge.criterion.comparator, 'lte')
assert.equal(challenge.criterion.threshold_bps, -50)
assert.equal(challengeEvidenceAliases(frozen)['1'], 'market')
for (const bad of [
  { evidence_refs: [0] },
  { evidence_refs: [99] },
  { evidence_refs: ['1'] },
  { evidence_refs: [1, 1] },
  { evidence_refs: [] },
  { threshold_bps: -50 },
  { threshold_bps: 0 },
  { threshold_bps: 5001 },
  { horizon_hours: 2 },
  { proposal_sha256: frozen.proposal_sha256 },
])
  assert.throws(() => validateChallengeForm({ ...form, ...bad }, frozen))
const altered = freezeResearch(
  { ...snapshot, facts: { ...snapshot.facts, market: { different_public_snapshot: true } } },
  reports,
  frozen.proposal,
  1000,
)
assert.deepEqual(validateChallengeForm(form, altered).evidence_ids, altered.evidence_ids.slice(0, 2))
assert.notDeepEqual(validateChallengeForm(form, altered).evidence_ids, challenge.evidence_ids)
console.log(
  'ok compact research form binds exact ticket-owned proposal/evidence hashes and scoped aliases without accepting extra authority',
)
