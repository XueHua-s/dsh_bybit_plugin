import { exactKeys, record, RESEARCH_ID } from './research-team-contract.js'
import { validateChallenge, type FrozenResearch, type ThesisChallenge } from './research-thesis-challenge.js'

const fields = ['counter_case', 'evidence_refs', 'threshold_bps', 'horizon_hours']
export const CHALLENGE_PARAMETERS = {
  type: 'object',
  additionalProperties: false,
  required: ['ticket', 'report'],
  properties: {
    ticket: { type: 'string', pattern: RESEARCH_ID.source },
    report: {
      type: 'object',
      additionalProperties: false,
      required: fields,
      properties: {
        counter_case: { type: 'string', minLength: 1, maxLength: 500 },
        evidence_refs: {
          type: 'array',
          minItems: 1,
          maxItems: 4,
          uniqueItems: true,
          items: { type: 'integer', minimum: 1, maximum: 14 },
        },
        threshold_bps: { type: 'number', minimum: 10, maximum: 5000 },
        horizon_hours: { type: 'integer', enum: [1, 4, 24] },
      },
    },
  },
}

/** Short aliases are scoped to the exact frozen manifest, never to model-supplied hashes. */
export function challengeEvidenceAliases(frozen: FrozenResearch): Record<string, string> {
  return Object.fromEntries(frozen.evidence_ids.map((id, index) => [index + 1, id.split(':')[0] ?? '']))
}

/** Preserve the exact proposal/evidence and root digests without repeating opaque per-entry hashes. */
export function challengePromptEvidence(frozen: FrozenResearch) {
  return {
    frozen: {
      version: frozen.version,
      frozen_at_ms: frozen.frozen_at_ms,
      proposal: frozen.proposal,
      proposal_sha256: frozen.proposal_sha256,
      evidence: frozen.evidence,
      evidence_sha256: frozen.evidence_sha256,
    },
    evidence_aliases: challengeEvidenceAliases(frozen),
  }
}

/** The single-use ticket owns the SHA binding; the specialist owns the counter-case and measurable choices. */
export function validateChallengeForm(value: unknown, frozen: FrozenResearch): ThesisChallenge {
  const input = record(value)
  exactKeys(input, fields)
  const refs = input.evidence_refs
  const threshold = input.threshold_bps
  if (
    !Array.isArray(refs) ||
    refs.length < 1 ||
    refs.length > 4 ||
    new Set(refs).size !== refs.length ||
    refs.some(
      (ref) => typeof ref !== 'number' || !Number.isSafeInteger(ref) || ref < 1 || ref > frozen.evidence_ids.length,
    ) ||
    typeof threshold !== 'number' ||
    !Number.isFinite(threshold) ||
    threshold < 10 ||
    threshold > 5000
  )
    throw new Error('invalid_research_challenge')
  const direction = frozen.proposal.direction
  return validateChallenge(
    {
      proposal_sha256: frozen.proposal_sha256,
      evidence_sha256: frozen.evidence_sha256,
      counter_case: input.counter_case,
      evidence_ids: refs.map((ref: number) => frozen.evidence_ids[ref - 1]),
      criterion: {
        metric: direction === 'flat' ? 'absolute_price_return_bps' : 'price_return_bps',
        comparator: direction === 'long' ? 'lte' : 'gte',
        threshold_bps: direction === 'long' ? -threshold : threshold,
        horizon_hours: input.horizon_hours,
      },
    },
    frozen,
  )
}
