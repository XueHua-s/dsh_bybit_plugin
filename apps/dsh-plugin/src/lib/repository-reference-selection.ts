import { isResearchReferenceId, type ResearchReferenceId } from './repository-evidence.js'
import {
  REVIEWED_REPOSITORIES,
  type ReviewedFile,
  type ReviewedRepository,
  type ReviewedSnapshot,
} from './reviewed-repositories.js'

export const REVIEWED_REPOSITORY_NAMES = REVIEWED_REPOSITORIES.map((item) => item.repository)
export type ReferenceSelection =
  | { mode: 'legacy'; id: ResearchReferenceId }
  | {
      mode: 'repository'
      repository: ReviewedRepository
      snapshot: ReviewedSnapshot
      file: ReviewedFile
      revisionSpecified: boolean
      pathSpecified: boolean
    }
type SelectionReason =
  | 'repository_not_reviewed'
  | 'revision_not_reviewed'
  | 'path_not_reviewed_at_selected_commit'
  | 'readme_path_not_reviewed_use_actual_path'
export type SelectionFailure = {
  ok: false
  code: 'invalid_research_reference' | 'reviewed_reference_unavailable'
  reason?: SelectionReason
  availableRepositories?: string[]
  availableSelections?: ReturnType<typeof repositoryChoices>
  suggestedPaths?: string[]
}

/** Choices are an index of reviewed evidence, never a claim that any live read succeeded. */
export function repositoryChoices(repository: ReviewedRepository) {
  return repository.snapshots.map((snapshot) => ({
    commit: snapshot.commit,
    revisionNames: revisionNames(snapshot),
    defaultSourcePath: snapshot.defaultSourcePath,
    defaultReadmePath: snapshot.defaultReadmePath,
    paths: snapshot.files.map((file) => ({ path: file[1], kind: file[0] })),
  }))
}

function revisionNames(snapshot: ReviewedSnapshot): string[] {
  const versions = snapshot.versions.flatMap((version) => {
    const value = version[1]
    return value === null ? [] : value.startsWith('v') ? [value, value.slice(1)] : [value]
  })
  return [...new Set([snapshot.commit, ...snapshot.labels, ...versions])]
}

function unavailable(reason: SelectionReason, repository?: ReviewedRepository): SelectionFailure {
  return {
    ok: false,
    code: 'reviewed_reference_unavailable',
    reason,
    availableRepositories: REVIEWED_REPOSITORY_NAMES,
    availableSelections: repository === undefined ? [] : repositoryChoices(repository),
  }
}

function repositoryName(value: string): string | undefined {
  if (!value.includes('://')) return value.toLowerCase()
  try {
    const url = new URL(value)
    if (url.protocol !== 'https:' || url.hostname !== 'github.com' || url.port !== '' || url.username || url.password)
      return undefined
    const root = /^\/([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+)\/?$/u.exec(url.pathname)?.[1]
    return root?.toLowerCase()
  } catch {
    return undefined
  }
}

/** Resolve only audited names and exact snapshot/file membership; explicit misses never fall back. */
export function selectResearchReference(args: Record<string, unknown>): ReferenceSelection | SelectionFailure {
  const invalid = { ok: false, code: 'invalid_research_reference' } as const
  const keys = Object.keys(args)
  if (Object.hasOwn(args, 'id')) {
    return keys.length === 1 && isResearchReferenceId(args.id) ? { mode: 'legacy', id: args.id } : invalid
  }
  if (
    keys.some((key) => !['repository', 'revision', 'path'].includes(key)) ||
    typeof args.repository !== 'string' ||
    args.repository.length < 1 ||
    args.repository.length > 2048 ||
    (Object.hasOwn(args, 'revision') &&
      (typeof args.revision !== 'string' || args.revision.length < 1 || args.revision.length > 96)) ||
    (Object.hasOwn(args, 'path') && (typeof args.path !== 'string' || args.path.length < 1 || args.path.length > 240))
  )
    return invalid
  // A pasted project URL is only an index key. Its query/fragment is never fetched or reflected.
  const name = repositoryName(args.repository)
  const repository = REVIEWED_REPOSITORIES.find(
    (item) => item.repository.toLowerCase() === name || item.repository.split('/')[1]?.toLowerCase() === name,
  )
  if (repository === undefined) return unavailable('repository_not_reviewed')
  const revisionSpecified = typeof args.revision === 'string'
  const matches = repository.snapshots.filter((snapshot) =>
    revisionSpecified
      ? revisionNames(snapshot).includes(String(args.revision))
      : snapshot.commit === repository.defaultCommit,
  )
  if (matches.length !== 1) return unavailable('revision_not_reviewed', repository)
  const snapshot = matches[0]
  if (snapshot === undefined) return unavailable('revision_not_reviewed', repository)
  const pathSpecified = typeof args.path === 'string'
  const file = snapshot.files.find((item) => item[1] === (pathSpecified ? args.path : snapshot.defaultSourcePath))
  if (file === undefined) {
    if (typeof args.path === 'string' && /^readme(?:\.(?:md|rst|txt))?$/iu.test(args.path)) {
      return {
        ...unavailable('readme_path_not_reviewed_use_actual_path', repository),
        suggestedPaths: [snapshot.defaultReadmePath],
      }
    }
    return unavailable('path_not_reviewed_at_selected_commit', repository)
  }
  return { mode: 'repository', repository, snapshot, file, revisionSpecified, pathSpecified }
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
        "The user's GitHub project root URL, owner/name or reviewed project name. Keep their target; query/fragment on root URLs is ignored locally.",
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
