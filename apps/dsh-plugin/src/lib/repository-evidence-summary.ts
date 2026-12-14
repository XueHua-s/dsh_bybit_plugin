import type { ArtifactProof } from './repository-source-evidence.js'

const text = { type: 'string' }
const literal = (value: string | boolean) => ({ type: typeof value, const: value })
const fields = (properties: Record<string, unknown>) => ({
  type: 'object',
  additionalProperties: false,
  required: Object.keys(properties),
  properties,
})
const artifact = fields({
  path: text,
  licenseScope: { oneOf: [text, { type: 'null' }] },
  verification: { type: 'string', enum: ['matched', 'unavailable', 'digest_mismatch'] },
  rawFile: {
    type: 'string',
    enum: ['complete_raw_digest_matched', 'complete_raw_digest_mismatched', 'raw_file_not_obtained'],
  },
  display: { type: 'string', enum: ['bounded_normalized_excerpt', 'not_shown'] },
  excerptTruncated: { type: 'boolean' },
})
export const EVIDENCE_SUMMARY_SCHEMA = fields({
  targetResolved: literal(true),
  selectedTarget: fields({ repository: text, commit: text, path: text }),
  source: artifact,
  implementationEntry: { oneOf: [artifact, { type: 'null' }] },
  licenses: { type: 'array', items: artifact },
  completeWorkflowReviewed: literal(false),
  legalConclusion: literal(false),
  message: text,
})

function summarize(proof: ArtifactProof) {
  return {
    path: proof.path,
    licenseScope: proof.licenseScope,
    verification: proof.verification,
    rawFile:
      proof.verification === 'matched'
        ? 'complete_raw_digest_matched'
        : proof.verification === 'digest_mismatch'
          ? 'complete_raw_digest_mismatched'
          : 'raw_file_not_obtained',
    display: proof.excerpt === null ? 'not_shown' : 'bounded_normalized_excerpt',
    excerptTruncated: proof.excerptTruncated,
  }
}

/** Deterministic receipt presentation; selection success is never promoted to verification or legal success. */
export function repositoryEvidenceSummary(
  repository: string,
  commit: string,
  source: ArtifactProof,
  implementationEntry: ArtifactProof | null,
  licenses: readonly ArtifactProof[],
) {
  const counts = (state: ArtifactProof['verification']) =>
    licenses.filter((proof) => proof.verification === state).length
  return {
    targetResolved: true,
    selectedTarget: { repository, commit, path: source.path },
    source: summarize(source),
    implementationEntry: implementationEntry === null ? null : summarize(implementationEntry),
    licenses: licenses.map(summarize),
    completeWorkflowReviewed: false,
    legalConclusion: false,
    message: `Target resolved. Source: ${source.verification}. Independent license proofs: ${counts('matched')} matched, ${counts('unavailable')} unavailable, ${counts('digest_mismatch')} digest mismatch. Hashes concern complete bounded raw files; displayed text is normalized and excerpt-limited. Complete workflow review and legal conclusions were not performed.`,
  }
}
