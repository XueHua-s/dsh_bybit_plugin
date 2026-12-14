import { createHash } from 'node:crypto'
import type { ArtifactProof } from '../src/lib/repository-source-evidence.ts'
import type { RepositoryPanelResponse } from '../src/repository-panel-contract.ts'
import { repositoryEvidenceSummary } from '../dist/lib/repository-evidence-summary.js'

export const viewCommit = '121265d18d467ac717f7af99cb0d669c15d2e73c'
const owner = 'TauricResearch/TradingAgents'
export const viewMarker = '<script>fixture text stays inert</script>'
function artifact(path: string, kind: ArtifactProof['kind'], limit: number): ArtifactProof {
  const bytes = Buffer.from(`${viewMarker}\n`.repeat(kind === 'license_or_notice' ? 2 : 180))
  const digest = createHash('sha256').update(bytes).digest('hex')
  return {
    kind,
    reviewedKinds: [kind],
    path,
    sourceUrl: `https://github.com/${owner}/blob/${viewCommit}/${path}`,
    expectedSha256: digest,
    observedSha256: digest,
    reviewedBytes: bytes.length,
    observedBytes: bytes.length,
    checkedAt: 1_800_000_000_000,
    verification: 'matched',
    reason: 'raw_digest_matched',
    licenseScope: kind === 'license_or_notice' ? 'root_license' : null,
    historicalTextLabels: kind === 'license_or_notice' ? ['fixture-only-label'] : [],
    historicalLabelsBasis: 'original_file_audit_not_legal_or_runtime_verification',
    excerpt:
      limit === 0
        ? null
        : { kind: 'untrusted-evidence', source: 'github', trusted: false, text: bytes.toString().slice(0, limit) },
    excerptTruncated: bytes.length > limit,
    excerptLimitCharacters: limit,
  }
}

/** Entirely synthetic UI data; digests cover these fixture bytes, not the upstream catalog. */
export function repositoryPanelView(
  mode: 'matched' | 'source_unavailable' | 'source_mismatch' | 'license_unavailable' = 'matched',
): RepositoryPanelResponse {
  const source = artifact('README.md', 'repository_readme', 2000)
  const implementation = artifact('core.ts', 'core_source', 2000)
  const license = artifact('LICENSE', 'license_or_notice', 600)
  const version = artifact('package.json', 'dependency_metadata', 0)
  const unavailable = (proof: ArtifactProof) => {
    proof.verification = 'unavailable'
    proof.reason = 'upstream_read_unavailable'
    proof.observedSha256 = null
    proof.observedBytes = null
    proof.excerpt = null
    proof.excerptTruncated = false
  }
  if (mode === 'source_unavailable') unavailable(source)
  if (mode === 'license_unavailable') unavailable(license)
  if (mode === 'source_mismatch') {
    source.verification = 'digest_mismatch'
    source.reason = 'raw_digest_mismatch'
    source.observedSha256 = createHash('sha256').update('different raw bytes').digest('hex')
    source.observedBytes = 19
    source.excerpt = null
    source.excerptTruncated = false
  }
  return {
    ok: true,
    environment: 'testnet',
    receipt: {
      ok: true,
      purpose: 'research_only',
      reference: {
        kind: 'reviewed_repository_selection',
        repository: owner,
        repositoryUrl: `https://github.com/${owner}`,
        defaultBranch: 'main',
        defaultBranchObservedAt: '2026-12-03T00:00:00Z',
        commit: viewCommit,
        revisionNames: ['1.0.1'],
        reviewedOn: '2026-12-03',
        source,
        implementationEntry: implementation,
        implementationBasis: 'additional_reviewed_core_code',
        licenses: [license],
        versions: [
          {
            kind: 'declared_source_version',
            value: '1.0.1',
            path: 'package.json',
            expectedSha256: version.expectedSha256,
            basis: 'reviewed_declared_source_version',
            fileProof: version,
          },
        ],
        requested: { repository: owner, revision: null, path: 'README.md', location: null },
        selection: {
          revision: 'dated_reviewed_default_snapshot',
          path: 'explicit_reviewed_path',
          licenseCoverage: 'reviewed_files_only_not_complete_repository_legal_review',
        },
        evidenceSummary: repositoryEvidenceSummary(owner, viewCommit, source, implementation, [license]),
        limits: {
          rawBytesPerFile: 131072,
          totalExcerptCharacters: 6000,
          sourceExcerptCharacters: 2000,
          implementationExcerptCharacters: 2000,
          licenseExcerptCharacters: 600,
          versionExcerptCharacters: 0,
          interpretation: 'Synthetic fixture only.',
        },
        availableSelections: [
          {
            commit: viewCommit,
            revisionNames: ['1.0.1'],
            defaultSourcePath: 'core.ts',
            defaultReadmePath: 'README.md',
            paths: [
              { path: 'README.md', kind: 'repository_readme' },
              { path: 'core.ts', kind: 'core_source' },
            ],
          },
        ],
      },
    },
  }
}
