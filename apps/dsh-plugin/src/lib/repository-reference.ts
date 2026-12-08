import { researchReferenceMetadata } from './repository-evidence.js'
import { repositoryChoices, selectResearchReference } from './repository-reference-selection.js'
import { readReviewedSelection } from './repository-source-evidence.js'
import { repositoryTargetMismatch, withTargetHints } from './repository-reference-intent.js'
import { repositoryEvidenceSummary } from './repository-evidence-summary.js'
import type { RepositoryTargets } from './repository-source-locator.js'

export { REFERENCE_INPUT } from './repository-reference-selection.js'
export { REFERENCE_DESCRIPTION, REFERENCE_OUTPUT } from './repository-reference-contract.js'

/** Direct reads only; the team's four-anchor reader has no user-turn fence or extra requests. */
export async function readRepositoryReference(
  args: Record<string, unknown>,
  signal?: AbortSignal,
  targetRepositories?: RepositoryTargets,
) {
  const requested = selectResearchReference(args)
  if (!('mode' in requested)) return withTargetHints(requested, targetRepositories)
  const legacy = requested.mode === 'legacy' ? researchReferenceMetadata(requested.id) : null
  const selected =
    legacy === null
      ? requested
      : selectResearchReference({
          repository: legacy.repository,
          revision: legacy.commit,
          path: legacy.sourcePath,
        })
  if (!('mode' in selected)) return withTargetHints(selected, targetRepositories)
  if (selected.mode !== 'repository') return { ok: false as const, code: 'invalid_research_reference' as const }
  const { repository, snapshot, file } = selected
  const mismatch = repositoryTargetMismatch(selected, targetRepositories)
  if (mismatch !== undefined) return mismatch
  const reference = await readReviewedSelection(repository, snapshot, file, signal)
  const proofs = {
    source: reference.source,
    licenses: reference.licenses,
    versions: reference.versions,
    implementationEntry: reference.implementationEntry,
    implementationBasis: reference.implementationBasis,
    limits: reference.limits,
    availableSelections: repositoryChoices(repository),
    requested: selected.requested,
    evidenceSummary: repositoryEvidenceSummary(
      repository.repository,
      snapshot.commit,
      reference.source,
      reference.implementationEntry,
      reference.licenses,
    ),
  }
  if (legacy !== null)
    return {
      ok: true as const,
      purpose: 'research_only',
      reference: {
        ...legacy,
        checkedAt: reference.source.checkedAt,
        verification: reference.source.verification,
        ...proofs,
        provenance: {
          selection: 'legacy_id_file_anchor',
          releaseSelection: 'not_a_repository_release_selector',
          licenseClaimSource: 'historical_local_audit_note_not_rechecked',
          warning:
            'The legacy license label is a historical note. Check each separate same-commit license proof below. This ID identifies only this fixed file, not another release.',
        },
      },
    }
  return {
    ok: true as const,
    purpose: 'research_only',
    reference: {
      ...reference,
      requested: proofs.requested,
      evidenceSummary: proofs.evidenceSummary,
      selection: {
        revision: selected.revisionSpecified ? 'explicit_reviewed_revision' : 'dated_reviewed_default_snapshot',
        path: selected.pathSpecified ? 'explicit_reviewed_path' : 'reviewed_default_source_path',
        licenseCoverage: 'reviewed_files_only_not_complete_repository_legal_review',
      },
      availableSelections: proofs.availableSelections,
    },
  }
}
