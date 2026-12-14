import { isResearchReferenceId, type ResearchReferenceId } from './repository-evidence.js'
import {
  REVIEWED_REPOSITORIES,
  type ReviewedFile,
  type ReviewedRepository,
  type ReviewedSnapshot,
} from './reviewed-repositories.js'
import {
  mergeSourceLocator,
  parseSourceLocator,
  reviewedRepository,
  reviewedRevisionNames,
  reviewedSnapshot,
  safeLocatorText,
  type LocatorReason,
} from './repository-source-locator.js'

export const REVIEWED_REPOSITORY_NAMES = REVIEWED_REPOSITORIES.map((item) => item.repository)
export type RequestedReference = {
  repository: string | null
  revision: string | null
  path: string | null
  location: string | null
}
export type ReferenceSelection =
  | { mode: 'legacy'; id: ResearchReferenceId }
  | {
      mode: 'repository'
      repository: ReviewedRepository
      snapshot: ReviewedSnapshot
      file: ReviewedFile
      revisionSpecified: boolean
      pathSpecified: boolean
      requested: RequestedReference
    }
type SelectionReason =
  | LocatorReason
  | 'repository_not_reviewed'
  | 'revision_not_reviewed'
  | 'path_not_reviewed_at_selected_commit'
  | 'readme_path_not_reviewed_use_actual_path'
export type SelectionFailure = {
  ok: false
  code: 'invalid_research_reference' | 'reviewed_reference_unavailable'
  reason?: SelectionReason
  message?: string
  requested?: RequestedReference
  repositoryIndex?: { repository: string; defaultBranch: string; defaultCommit: string; observedAt: string }
  availableRepositories?: string[]
  availableSelections?: ReturnType<typeof repositoryChoices>
  suggestedPaths?: string[]
}

/** Choices describe reviewed evidence, never success of a current HTTP read. */
export function repositoryChoices(repository: ReviewedRepository) {
  return repository.snapshots.map((snapshot) => ({
    commit: snapshot.commit,
    revisionNames: reviewedRevisionNames(snapshot),
    defaultSourcePath: snapshot.defaultSourcePath,
    defaultReadmePath: snapshot.defaultReadmePath,
    paths: snapshot.files.map((file) => ({ path: file[1], kind: file[0] })),
  }))
}
const messages: Record<SelectionReason, string> = {
  repository_not_reviewed:
    'Repository is not in the reviewed index. No file was fetched; choose the intended reviewed repository, not a substitute.',
  revision_not_reviewed:
    'Requested revision is not a unique reviewed snapshot. Choose a listed revision explicitly; the dated default was not substituted.',
  path_not_reviewed_at_selected_commit:
    'Requested path is not reviewed at this commit. The listed paths are choices, not files fetched for this request.',
  readme_path_not_reviewed_use_actual_path:
    'Requested README name is not reviewed. Use the actual suggested path explicitly; no alias or other source was fetched.',
  invalid_locator:
    'Invalid repository locator or selector path. Only canonical names and exact reviewed GitHub root/blob/raw locations are supported.',
  invalid_locator_encoding:
    'Locator encoding, separator or traversal is invalid. No URL was requested or normalized into another file.',
  locator_parameter_conflict:
    'File locator conflicts with an explicit revision or path. Keep one consistent target; nothing was fetched.',
  locator_ref_not_reviewed_or_ambiguous:
    'The URL ref/path split is not uniquely recorded in the reviewed index. Specify a listed revision and exact path; no branch was guessed.',
}
function unavailable(
  reason: SelectionReason,
  requested: RequestedReference,
  repository?: ReviewedRepository,
): SelectionFailure {
  return {
    ok: false,
    code:
      reason.startsWith('invalid_') || reason === 'locator_parameter_conflict'
        ? 'invalid_research_reference'
        : 'reviewed_reference_unavailable',
    reason,
    message: messages[reason],
    requested,
    availableRepositories: repository === undefined ? REVIEWED_REPOSITORY_NAMES : [repository.repository],
    availableSelections: repository === undefined ? [] : repositoryChoices(repository),
    ...(repository === undefined
      ? {}
      : {
          repositoryIndex: {
            repository: repository.repository,
            defaultBranch: repository.defaultBranch,
            defaultCommit: repository.defaultCommit,
            observedAt: repository.branchObservedAt,
          },
        }),
  }
}

/** Resolve only audited identities and exact snapshot/file membership; explicit misses never fall back. */
export function selectResearchReference(args: Record<string, unknown>): ReferenceSelection | SelectionFailure {
  const invalid = { ok: false, code: 'invalid_research_reference' } as const
  const keys = Object.keys(args)
  if (Object.hasOwn(args, 'id'))
    return keys.length === 1 && isResearchReferenceId(args.id) ? { mode: 'legacy', id: args.id } : invalid
  if (
    keys.some((key) => !['repository', 'revision', 'path'].includes(key)) ||
    typeof args.repository !== 'string' ||
    (Object.hasOwn(args, 'revision') && typeof args.revision !== 'string') ||
    (Object.hasOwn(args, 'path') && typeof args.path !== 'string')
  )
    return invalid
  const parsed = parseSourceLocator(args.repository)
  const locator = mergeSourceLocator(
    args.repository,
    typeof args.revision === 'string' ? args.revision : undefined,
    typeof args.path === 'string' ? args.path : undefined,
  )
  const requested: RequestedReference = {
    repository: parsed.repository ?? null,
    revision: safeLocatorText(args.revision, 96) ?? ('revision' in parsed ? (parsed.revision ?? null) : null),
    path: safeLocatorText(args.path, 240) ?? ('path' in parsed ? (parsed.path ?? null) : null),
    location:
      'location' in parsed
        ? (parsed.location ?? null)
        : 'revision' in parsed && parsed.revision !== undefined
          ? `${parsed.revision}/${parsed.path}`
          : null,
  }
  const repository = locator.repository === undefined ? undefined : reviewedRepository(locator.repository)
  if ('reason' in locator) return unavailable(locator.reason, requested, repository)
  if (repository === undefined) return unavailable('repository_not_reviewed', requested)
  const snapshot = reviewedSnapshot(repository, locator.revision)
  if (snapshot === undefined) return unavailable('revision_not_reviewed', requested, repository)
  const file = snapshot.files.find((item) => item[1] === (locator.path ?? snapshot.defaultSourcePath))
  if (file === undefined) {
    if (locator.path !== undefined && /^readme(?:\.(?:md|rst|txt))?$/iu.test(locator.path))
      return {
        ...unavailable('readme_path_not_reviewed_use_actual_path', requested, repository),
        suggestedPaths: [snapshot.defaultReadmePath],
      }
    return unavailable('path_not_reviewed_at_selected_commit', requested, repository)
  }
  return {
    mode: 'repository',
    repository,
    snapshot,
    file,
    revisionSpecified: locator.revision !== undefined,
    pathSpecified: locator.path !== undefined,
    requested,
  }
}

export const REFERENCE_INPUT = {
  type: 'object',
  additionalProperties: false,
  properties: {
    repository: {
      type: 'string',
      minLength: 1,
      maxLength: 2048,
      description:
        "The user's reviewed GitHub root/blob/raw URL, owner/name or project name. File links retain exact recorded ref/path; query/fragment is ignored locally and never fetched.",
    },
    revision: {
      type: 'string',
      minLength: 1,
      maxLength: 96,
      description: 'Preserve a named version/tag/commit or review label. Omit only when the user did not specify one.',
    },
    path: {
      type: 'string',
      minLength: 1,
      maxLength: 240,
      description:
        'Exact reviewed file; use README.md for project purpose. Omit for its default core file. Unmatched names return actual reviewed choices, never a silent alias.',
    },
    id: {
      type: 'string',
      minLength: 1,
      maxLength: 32,
      description: 'Compatibility file-anchor ID; use alone. Also returns source, separate licenses and version proof.',
    },
  },
  oneOf: [
    {
      type: 'object',
      required: ['repository'],
      additionalProperties: false,
      properties: { repository: { type: 'string' }, revision: { type: 'string' }, path: { type: 'string' } },
    },
    { type: 'object', required: ['id'], additionalProperties: false, properties: { id: { type: 'string' } } },
  ],
}
