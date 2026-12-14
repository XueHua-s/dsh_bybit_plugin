import { REVIEWED_REPOSITORIES, type ReviewedRepository, type ReviewedSnapshot } from './reviewed-repositories.js'

export type SourceLocator = { repository: string; revision?: string; path?: string }
export type LocatorReason =
  | 'invalid_locator'
  | 'invalid_locator_encoding'
  | 'locator_parameter_conflict'
  | 'locator_ref_not_reviewed_or_ambiguous'
export type LocatorFailure = { reason: LocatorReason; repository?: string; location?: string }
export type RepositoryTargets = ReadonlySet<string> & {
  readonly locators?: readonly (SourceLocator & { location?: string })[]
}
const unsafe = (value: string) =>
  /[\s\\]/u.test(value) ||
  Array.from(value).some((character) => character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127)
const identity = /^[A-Za-z0-9_.-]+(?:\/[A-Za-z0-9_.-]+)?$/u

export const safeLocatorText = (value: unknown, max: number): string | null =>
  typeof value === 'string' && value.length <= max && !unsafe(value) && !/[%?#]/u.test(value) ? value : null

export function reviewedRepository(name: string): ReviewedRepository | undefined {
  const key = name.toLowerCase()
  return REVIEWED_REPOSITORIES.find(
    (item) => item.repository.toLowerCase() === key || item.repository.split('/')[1]?.toLowerCase() === key,
  )
}

export function reviewedRevisionNames(snapshot: ReviewedSnapshot): string[] {
  return [
    ...new Set([
      snapshot.commit,
      ...snapshot.labels,
      ...snapshot.versions.flatMap((version) =>
        version[1] === null ? [] : version[1].startsWith('v') ? [version[1], version[1].slice(1)] : [version[1]],
      ),
    ]),
  ]
}

export function reviewedSnapshot(repository: ReviewedRepository, revision?: string): ReviewedSnapshot | undefined {
  const matches = repository.snapshots.filter((snapshot) =>
    revision === undefined
      ? snapshot.commit === repository.defaultCommit
      : reviewedRevisionNames(snapshot).includes(revision),
  )
  return matches.length === 1 ? matches[0] : undefined
}

function exactPath(value: string): boolean {
  return (
    value.length > 0 &&
    value.length <= 240 &&
    !unsafe(value) &&
    !/[?#%]/u.test(value) &&
    value.split('/').every((part) => part.length > 0 && part !== '.' && part !== '..')
  )
}

/** Local identity parsing only. Never fetch, preserve a query, normalize traversal or guess a branch. */
export function parseSourceLocator(value: string): SourceLocator | LocatorFailure {
  if (value.length < 1 || value.length > 2048 || unsafe(value)) return { reason: 'invalid_locator' }
  if (!value.includes('://')) {
    if (!identity.test(value)) return { reason: 'invalid_locator' }
    return { repository: reviewedRepository(value)?.repository ?? value }
  }
  // Inspect the original authority/path, before WHATWG URL normalization could erase dot segments.
  const match = /^https:\/\/(github\.com|raw\.githubusercontent\.com)(\/[^?#]*)?(?:[?#].*)?$/iu.exec(value)
  if (match === null) return { reason: 'invalid_locator' }
  const github = match[1]?.toLowerCase() === 'github.com'
  const encoded = (match[2] ?? '').split('/').slice(1)
  if (encoded.at(-1) === '') {
    if (!github || encoded.length !== 3) return { reason: 'invalid_locator' }
    encoded.pop()
  }
  let parts: string[]
  try {
    parts = encoded.map((part) => {
      const decoded = decodeURIComponent(part)
      if (!decoded || unsafe(decoded) || /[/%?#]/u.test(decoded) || decoded === '.' || decoded === '..')
        throw Error('invalid_encoding')
      return decoded
    })
  } catch {
    return { reason: 'invalid_locator_encoding' }
  }
  const [owner, project] = parts
  if (owner === undefined || project === undefined || !identity.test(`${owner}/${project}`))
    return { reason: 'invalid_locator' }
  const name = `${owner}/${project}`
  const repository = reviewedRepository(name)
  const canonical = repository?.repository ?? name
  if (github && parts.length === 2) return { repository: canonical }
  if (github && parts[2] !== 'blob' && parts[2] !== 'raw') return { reason: 'invalid_locator', repository: canonical }
  const tail = parts.slice(github ? 3 : 2).join('/')
  if (tail.length < 1 || tail.length > 337) return { reason: 'invalid_locator', repository: canonical }
  const candidates =
    repository?.snapshots.flatMap((snapshot) =>
      reviewedRevisionNames(snapshot)
        .filter((revision) => tail.startsWith(`${revision}/`))
        .map((revision) => ({ revision, path: tail.slice(revision.length + 1), commit: snapshot.commit })),
    ) ?? []
  const tuples = new Map(candidates.map((candidate) => [`${candidate.commit}/${candidate.path}`, candidate]))
  if (tuples.size > 1) return { reason: 'locator_ref_not_reviewed_or_ambiguous', repository: canonical, location: tail }
  const candidate = tuples.values().next().value
  const fixed = /^([a-f0-9]{40})\/(.+)$/u.exec(tail)
  const revision = candidate?.revision ?? fixed?.[1]
  const path = candidate?.path ?? fixed?.[2]
  if (revision === undefined || path === undefined)
    return { reason: 'locator_ref_not_reviewed_or_ambiguous', repository: canonical, location: tail }
  if (revision.length > 96 || !exactPath(path)) return { reason: 'invalid_locator', repository: canonical }
  return { repository: canonical, revision, path }
}

/** Merge explicit selectors without allowing a locator's fixed identity to be replaced. */
export function mergeSourceLocator(value: string, revision?: string, path?: string): SourceLocator | LocatorFailure {
  const parsed = parseSourceLocator(value)
  if ('reason' in parsed) return parsed
  if (
    (revision !== undefined &&
      (revision.length < 1 || revision.length > 96 || unsafe(revision) || /[%?#]/u.test(revision))) ||
    (path !== undefined && !exactPath(path))
  )
    return { reason: 'invalid_locator', repository: parsed.repository }
  const repository = reviewedRepository(parsed.repository)
  const sameRevision =
    parsed.revision === revision ||
    (repository !== undefined &&
      reviewedSnapshot(repository, parsed.revision)?.commit !== undefined &&
      reviewedSnapshot(repository, parsed.revision)?.commit === reviewedSnapshot(repository, revision)?.commit)
  if (
    (parsed.revision !== undefined && revision !== undefined && !sameRevision) ||
    (parsed.path !== undefined && path !== undefined && parsed.path !== path)
  )
    return { reason: 'locator_parameter_conflict', repository: parsed.repository }
  const selectedRevision = parsed.revision ?? revision
  const selectedPath = parsed.path ?? path
  return {
    repository: parsed.repository,
    ...(selectedRevision === undefined ? {} : { revision: selectedRevision }),
    ...(selectedPath === undefined ? {} : { path: selectedPath }),
  }
}
