import { REVIEWED_REPOSITORIES } from './reviewed-repositories.js'
import { reviewedSnapshot, type RepositoryTargets } from './repository-source-locator.js'
import type { ReferenceSelection, SelectionFailure } from './repository-reference-selection.js'

/** Only canonical identities/parsed selectors are returned; never user messages or query strings. */
function targetHints(targets: RepositoryTargets) {
  const known = REVIEWED_REPOSITORIES.filter((item) => targets.has(item.repository.toLowerCase()))
  const suggestedCalls = known.flatMap((repository) => {
    const fixed =
      targets.locators?.filter((item) => item.repository.toLowerCase() === repository.repository.toLowerCase()) ?? []
    return fixed.length === 0
      ? [{ repository: repository.repository }]
      : fixed.map((item) => ({
          repository:
            item.location === undefined
              ? repository.repository
              : `https://github.com/${repository.repository}/blob/${item.location}`,
          ...(item.revision === undefined ? {} : { revision: item.revision }),
          ...(item.path === undefined ? {} : { path: item.path }),
        }))
  })
  return { targetRepositories: known.map((item) => item.repository), suggestedCalls }
}

/** A failed selection stays failed; current reliable targets are only recovery hints. */
export function withTargetHints(failure: SelectionFailure, targets?: RepositoryTargets) {
  return targets === undefined || targets.size === 0
    ? failure
    : {
        ...failure,
        ...targetHints(targets),
        message: `${failure.message ?? 'Selection did not resolve.'} Current user target hints are included; no substitute was fetched.`,
      }
}

export function repositoryTargetMismatch(
  selected: Extract<ReferenceSelection, { mode: 'repository' }>,
  targets?: RepositoryTargets,
) {
  if (targets === undefined || targets.size === 0) return undefined
  const sameRepository = targets.has(selected.repository.repository.toLowerCase())
  const fixed =
    targets.locators?.filter(
      (item) => item.repository.toLowerCase() === selected.repository.repository.toLowerCase(),
    ) ?? []
  const sameFile =
    fixed.length === 0 ||
    fixed.some(
      (item) =>
        item.location === undefined &&
        item.path === selected.file[1] &&
        reviewedSnapshot(selected.repository, item.revision)?.commit === selected.snapshot.commit,
    )
  if (sameRepository && sameFile) return undefined
  return {
    ok: false as const,
    code: 'research_reference_target_mismatch' as const,
    reason: sameRepository
      ? ('explicit_user_locator_mismatch' as const)
      : ('explicit_user_repository_mismatch' as const),
    ...targetHints(targets),
    requested: selected.requested,
    message: sameRepository
      ? 'The current user linked a different exact file or reviewed revision in this repository. Preserve that locator; no files were fetched.'
      : 'The current user named a different repository. Preserve their target and any linked revision/path; no files were fetched.',
  }
}
