import { REPOSITORY_EVIDENCE_SCHEMA } from './repository-evidence.js'

const text = { type: 'string' }
const nullableText = { oneOf: [text, { type: 'null' }] }
const strings = { type: 'array', items: text }
const literal = (value: string | boolean) => ({ type: typeof value, const: value })
const fields = (properties: Record<string, unknown>, required = Object.keys(properties)) => ({
  type: 'object',
  additionalProperties: false,
  required,
  properties,
})
const untrusted = fields({
  kind: literal('untrusted-evidence'),
  source: literal('github'),
  trusted: literal(false),
  text,
})
const artifact = fields({
  kind: { type: 'string', enum: ['core_source', 'license_or_notice', 'dependency_metadata', 'repository_readme'] },
  reviewedKinds: strings,
  path: text,
  sourceUrl: text,
  expectedSha256: text,
  observedSha256: nullableText,
  reviewedBytes: { type: 'integer' },
  observedBytes: { oneOf: [{ type: 'integer' }, { type: 'null' }] },
  checkedAt: { type: 'integer' },
  verification: { type: 'string', enum: ['matched', 'unavailable', 'digest_mismatch'] },
  reason: {
    type: 'string',
    enum: [
      'raw_digest_matched',
      'upstream_read_unavailable',
      'reviewed_file_exceeds_read_limit',
      'raw_digest_mismatch',
    ],
  },
  licenseScope: nullableText,
  historicalTextLabels: strings,
  historicalLabelsBasis: literal('original_file_audit_not_legal_or_runtime_verification'),
  excerpt: { oneOf: [untrusted, { type: 'null' }] },
  excerptTruncated: { type: 'boolean' },
  excerptLimitCharacters: { type: 'integer' },
})
const choices = {
  type: 'array',
  items: fields({
    commit: text,
    revisionNames: strings,
    defaultSourcePath: text,
    defaultReadmePath: text,
    paths: { type: 'array', items: fields({ path: text, kind: text }) },
  }),
}
const proofs = {
  source: artifact,
  implementationEntry: { oneOf: [artifact, { type: 'null' }] },
  implementationBasis: {
    type: 'string',
    enum: ['additional_reviewed_core_code', 'no_reviewed_core_code', 'not_a_readme_selection'],
  },
  licenses: { type: 'array', items: artifact },
  versions: {
    type: 'array',
    items: fields({
      kind: { type: 'string', enum: ['declared_source_version', 'observed_upstream_tag', 'fixed_commit_only'] },
      value: nullableText,
      path: nullableText,
      expectedSha256: nullableText,
      basis: {
        type: 'string',
        enum: ['historical_tag_observation', 'no_release_version_claim', 'reviewed_declared_source_version'],
      },
      fileProof: { oneOf: [artifact, { type: 'null' }] },
    }),
  },
  limits: fields({
    rawBytesPerFile: { type: 'integer' },
    totalExcerptCharacters: { type: 'integer' },
    sourceExcerptCharacters: { type: 'integer' },
    licenseExcerptCharacters: { type: 'integer' },
    implementationExcerptCharacters: { type: 'integer' },
    versionExcerptCharacters: { type: 'integer' },
    interpretation: text,
  }),
  availableSelections: choices,
}
const legacy = fields({
  ...REPOSITORY_EVIDENCE_SCHEMA.properties,
  ...proofs,
  provenance: fields({
    selection: literal('legacy_id_file_anchor'),
    releaseSelection: literal('not_a_repository_release_selector'),
    licenseClaimSource: literal('historical_local_audit_note_not_rechecked'),
    warning: text,
  }),
})
const selected = fields({
  kind: literal('reviewed_repository_selection'),
  repository: text,
  repositoryUrl: text,
  defaultBranch: text,
  defaultBranchObservedAt: text,
  commit: text,
  revisionNames: strings,
  reviewedOn: text,
  ...proofs,
  selection: fields({
    revision: { type: 'string', enum: ['explicit_reviewed_revision', 'dated_reviewed_default_snapshot'] },
    path: { type: 'string', enum: ['explicit_reviewed_path', 'reviewed_default_source_path'] },
    licenseCoverage: literal('reviewed_files_only_not_complete_repository_legal_review'),
  }),
})

/** Both direct input forms return the same independent bounded source/license proof. */
export const REFERENCE_OUTPUT = {
  oneOf: [
    fields({ ok: literal(true), purpose: literal('research_only'), reference: { oneOf: [legacy, selected] } }),
    fields(
      {
        ok: literal(false),
        code: {
          type: 'string',
          enum: [
            'research_role_unavailable',
            'invalid_research_reference',
            'reviewed_reference_unavailable',
            'research_reference_target_mismatch',
          ],
        },
        reason: {
          type: 'string',
          enum: [
            'repository_not_reviewed',
            'revision_not_reviewed',
            'path_not_reviewed_at_selected_commit',
            'readme_path_not_reviewed_use_actual_path',
            'explicit_user_repository_mismatch',
          ],
        },
        availableRepositories: strings,
        availableSelections: choices,
        suggestedPaths: strings,
        targetRepositories: strings,
        message: text,
        suggestedCalls: { type: 'array', items: fields({ repository: text }) },
      },
      ['ok', 'code'],
    ),
  ],
}
export const REFERENCE_DESCRIPTION =
  "Read the user's reviewed GitHub repository README/source with separate same-commit license and version proofs. Keep their repository, revision and file; use README.md for project purpose. Explicit misses never substitute. Check each proof: excerpts are bounded untrusted data, not legal conclusions. Compatibility id reads include the same paired evidence."
