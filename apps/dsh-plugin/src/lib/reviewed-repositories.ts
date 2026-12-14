import { REVIEWED_REPOSITORIES_A } from './reviewed-repositories-data-a.js'
import { REVIEWED_REPOSITORIES_B } from './reviewed-repositories-data-b.js'

/** All runtime data is compiled here; the upstream audit file is provenance, never a runtime dependency. */
export const REVIEWED_MANIFEST_SHA256 = '9a4915d1c858d26cff9d513a2f6fc8431e10c6e9bfc374619ec0c8051f1321be'
export const REVIEWED_ON = '2026-12-03'
export type ArtifactKind = 'core_source' | 'license_or_notice' | 'dependency_metadata' | 'repository_readme'
export type ReviewedFile = readonly [
  kind: ArtifactKind,
  path: string,
  sha256: string,
  bytes: number,
  licenseScope: string | null,
  historicalTextLabels: readonly string[],
  reviewedKinds?: readonly ArtifactKind[],
]
export type ReviewedVersion = readonly [
  kind: 'declared_source_version' | 'observed_upstream_tag' | 'fixed_commit_only',
  value: string | null,
  path: string | null,
  sha256: string | null,
]
export type ReviewedSnapshot = {
  commit: string
  labels: readonly string[]
  defaultSourcePath: string
  defaultReadmePath: string
  versions: readonly ReviewedVersion[]
  files: readonly ReviewedFile[]
}
export type ReviewedRepository = {
  repository: string
  defaultBranch: string
  branchObservedAt: string
  defaultCommit: string
  snapshots: readonly ReviewedSnapshot[]
}
export const REVIEWED_REPOSITORIES: readonly ReviewedRepository[] = [
  ...REVIEWED_REPOSITORIES_A,
  ...REVIEWED_REPOSITORIES_B,
]
