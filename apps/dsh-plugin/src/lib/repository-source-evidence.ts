import { createHash } from 'node:crypto'
import { readPublicEvidence } from './public-evidence-http.js'
import { evidenceEnvelope, type UntrustedText } from './trust.js'
import {
  REVIEWED_ON,
  type ReviewedFile,
  type ReviewedRepository,
  type ReviewedSnapshot,
} from './reviewed-repositories.js'

export type ArtifactProof = {
  kind: ReviewedFile[0]
  reviewedKinds: readonly ReviewedFile[0][]
  path: string
  sourceUrl: string
  expectedSha256: string
  observedSha256: string | null
  reviewedBytes: number
  observedBytes: number | null
  checkedAt: number
  verification: 'matched' | 'unavailable' | 'digest_mismatch'
  reason:
    | 'raw_digest_matched'
    | 'upstream_read_unavailable'
    | 'reviewed_file_exceeds_read_limit'
    | 'raw_digest_mismatch'
  licenseScope: string | null
  historicalTextLabels: readonly string[]
  historicalLabelsBasis: 'original_file_audit_not_legal_or_runtime_verification'
  excerpt: UntrustedText | null
  excerptTruncated: boolean
  excerptLimitCharacters: number
}

/** Raw-byte proof and display text are separate: a matched excerpt never grants trust or execution. */
export async function readReviewedArtifact(
  repository: string,
  commit: string,
  file: ReviewedFile,
  signal?: AbortSignal,
): Promise<ArtifactProof> {
  const [kind, path, expectedSha256, reviewedBytes, licenseScope, historicalTextLabels, reviewedKinds = [kind]] = file
  const base = {
    kind,
    reviewedKinds,
    path,
    expectedSha256,
    reviewedBytes,
    licenseScope,
    historicalTextLabels,
    historicalLabelsBasis: 'original_file_audit_not_legal_or_runtime_verification' as const,
    sourceUrl: `https://github.com/${repository}/blob/${commit}/${path}`,
  }
  const unavailable = (reason: 'upstream_read_unavailable' | 'reviewed_file_exceeds_read_limit'): ArtifactProof => ({
    ...base,
    observedSha256: null,
    observedBytes: null,
    checkedAt: Date.now(),
    verification: 'unavailable',
    reason,
    excerpt: null,
    excerptTruncated: false,
    excerptLimitCharacters: 3000,
  })
  if (reviewedBytes > 128 * 1024) return unavailable('reviewed_file_exceeds_read_limit')
  try {
    const bytes = await readPublicEvidence(
      new URL(`${repository}/${commit}/${path}`, 'https://raw.githubusercontent.com/'),
      ['text/plain'],
      signal,
    )
    const observedSha256 = createHash('sha256').update(bytes).digest('hex')
    const matched = observedSha256 === expectedSha256
    const text = matched ? bytes.toString('utf8') : ''
    const envelope = matched ? evidenceEnvelope(text, 'github') : null
    return {
      ...base,
      observedSha256,
      observedBytes: bytes.length,
      checkedAt: Date.now(),
      verification: matched ? 'matched' : 'digest_mismatch',
      reason: matched ? 'raw_digest_matched' : 'raw_digest_mismatch',
      excerpt: envelope === null ? null : { ...envelope, text: envelope.text.slice(0, 3000) },
      excerptTruncated: matched && (text.length > 3000 || (envelope?.text.length ?? 0) > 3000),
      excerptLimitCharacters: 3000,
    }
  } catch {
    return unavailable('upstream_read_unavailable')
  }
}

/** Read only the already selected snapshot. Every license and version file keeps its own outcome. */
export async function readReviewedSelection(
  repository: ReviewedRepository,
  snapshot: ReviewedSnapshot,
  file: ReviewedFile,
  signal?: AbortSignal,
) {
  const pending = new Map<string, Promise<ArtifactProof>>()
  const read = (item: ReviewedFile, excerptLimit: number) => {
    let result = pending.get(item[1])
    if (result === undefined) {
      result = readReviewedArtifact(repository.repository, snapshot.commit, item, signal)
      pending.set(item[1], result)
    }
    return result.then((proof) => ({
      ...proof,
      excerpt:
        proof.excerpt === null || excerptLimit === 0
          ? null
          : { ...proof.excerpt, text: proof.excerpt.text.slice(0, excerptLimit) },
      excerptTruncated: proof.excerptTruncated || (proof.excerpt?.text.length ?? 0) > excerptLimit,
      excerptLimitCharacters: excerptLimit,
    }))
  }
  const licenses = snapshot.files.filter((item) => item[0] === 'license_or_notice')
  const coreCode = snapshot.files.filter(
    (item) => item[0] === 'core_source' && /\.(?:py|ts|tsx|js|mjs|rs)$/u.test(item[1]),
  )
  const implementation =
    file[0] === 'repository_readme'
      ? (coreCode.find((item) => item[1] === snapshot.defaultSourcePath) ?? coreCode[0])
      : undefined
  const sourceLimit = implementation === undefined ? 3000 : 2000
  const implementationLimit = implementation === undefined ? 0 : 2000
  const licenseExcerptLimit = Math.min(
    600,
    Math.floor((6000 - sourceLimit - implementationLimit) / Math.max(1, licenses.length)),
  )
  const [source, implementationEntry, licenseProofs, versions] = await Promise.all([
    read(file, sourceLimit),
    implementation === undefined ? null : read(implementation, implementationLimit),
    Promise.all(licenses.map((item) => read(item, licenseExcerptLimit))),
    Promise.all(
      snapshot.versions.map(async ([kind, value, path, sha256]) => {
        const metadata = snapshot.files.find((item) => item[1] === path && item[2] === sha256)
        return {
          kind,
          value,
          path,
          expectedSha256: sha256,
          basis:
            kind === 'observed_upstream_tag'
              ? 'historical_tag_observation'
              : kind === 'fixed_commit_only'
                ? 'no_release_version_claim'
                : 'reviewed_declared_source_version',
          fileProof: metadata === undefined ? null : await read(metadata, 0),
        }
      }),
    ),
  ])
  return {
    kind: 'reviewed_repository_selection' as const,
    repository: repository.repository,
    repositoryUrl: `https://github.com/${repository.repository}`,
    defaultBranch: repository.defaultBranch,
    defaultBranchObservedAt: repository.branchObservedAt,
    commit: snapshot.commit,
    revisionNames: snapshot.labels,
    reviewedOn: REVIEWED_ON,
    source,
    implementationEntry,
    implementationBasis:
      implementation !== undefined
        ? 'additional_reviewed_core_code'
        : file[0] === 'repository_readme'
          ? 'no_reviewed_core_code'
          : 'not_a_readme_selection',
    licenses: licenseProofs,
    versions,
    limits: {
      rawBytesPerFile: 128 * 1024,
      totalExcerptCharacters: 6000,
      sourceExcerptCharacters: sourceLimit,
      implementationExcerptCharacters: implementationLimit,
      licenseExcerptCharacters: licenseExcerptLimit,
      versionExcerptCharacters: 0,
      interpretation:
        'README is project self-description. An additional reviewed core-code file is separate evidence, never a substitute for the selected file or a complete code review. Each verification concerns only that raw file. Excerpts are normalized untrusted data; truncation limits review. Historical labels are not legal conclusions. Missing root NOTICE is not proof of no notices elsewhere.',
    },
  }
}
