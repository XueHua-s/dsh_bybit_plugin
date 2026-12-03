import { researchReferenceMetadata } from './repository-evidence.js'
import {
  repositoryChoices,
  selectResearchReference,
  REVIEWED_REPOSITORY_NAMES,
} from './repository-reference-selection.js'
import { readReviewedSelection } from './repository-source-evidence.js'

export { REFERENCE_INPUT } from './repository-reference-selection.js'
export { REFERENCE_DESCRIPTION, REFERENCE_OUTPUT } from './repository-reference-contract.js'

/** Direct reads only; the team's four-anchor reader has no user-turn fence or extra requests. */
export async function readRepositoryReference(
  args: Record<string, unknown>,
  signal?: AbortSignal,
  targetRepositories?: ReadonlySet<string>,
) {
  const requested = selectResearchReference(args)
  if (!('mode' in requested)) return requested
  const legacy = requested.mode === 'legacy' ? researchReferenceMetadata(requested.id) : null
  const selected =
    legacy === null
      ? requested
      : selectResearchReference({
          repository: legacy.repository,
          revision: legacy.commit,
          path: legacy.sourcePath,
        })
  if (!('mode' in selected) || selected.mode !== 'repository') return selected
  const { repository, snapshot, file } = selected
  if (
    targetRepositories !== undefined &&
    targetRepositories.size > 0 &&
    !targetRepositories.has(repository.repository.toLowerCase())
  ) {
    const targets = REVIEWED_REPOSITORY_NAMES.filter((name) => targetRepositories.has(name.toLowerCase()))
    return {
      ok: false,
      code: 'research_reference_target_mismatch',
      reason: 'explicit_user_repository_mismatch',
      targetRepositories: targets,
      suggestedCalls: targets.map((name) => ({ repository: name })),
      message:
        'The current user named a different repository. Retry their repository and preserve any revision/path they named, or report it is not reviewed. Suggestions select only the repository, not a user-named file. No files were fetched.',
    }
  }
  const reference = await readReviewedSelection(repository, snapshot, file, signal)
  const proofs = {
    source: reference.source,
    licenses: reference.licenses,
    versions: reference.versions,
    implementationEntry: reference.implementationEntry,
    implementationBasis: reference.implementationBasis,
    limits: reference.limits,
    availableSelections: repositoryChoices(repository),
  }
  if (legacy !== null)
    return {
      ok: true,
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
    ok: true,
    purpose: 'research_only',
    reference: {
      ...reference,
      selection: {
        revision: selected.revisionSpecified ? 'explicit_reviewed_revision' : 'dated_reviewed_default_snapshot',
        path: selected.pathSpecified ? 'explicit_reviewed_path' : 'reviewed_default_source_path',
        licenseCoverage: 'reviewed_files_only_not_complete_repository_legal_review',
      },
      availableSelections: proofs.availableSelections,
    },
  }
}
