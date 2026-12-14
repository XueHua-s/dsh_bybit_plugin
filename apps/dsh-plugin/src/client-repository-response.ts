import type { ArtifactProof } from './lib/repository-source-evidence.js'
import type { RepositoryPanelResponse } from './repository-panel-contract.js'

const record = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null
const text = (value: unknown, cap = 240): value is string => typeof value === 'string' && value.length <= cap
const integer = (value: unknown, cap = Number.MAX_SAFE_INTEGER) =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 && value <= cap
const hash = (value: unknown) => typeof value === 'string' && /^[a-f0-9]{64}$/u.test(value)
const strings = (value: unknown, cap: number, length = 240) =>
  Array.isArray(value) && value.length <= cap && value.every((item: unknown) => text(item, length))
const states = new Set(['matched', 'unavailable', 'digest_mismatch'])

function artifact(value: unknown, repository: string, commit: string): value is ArtifactProof {
  const proof = record(value)
  if (
    proof === null ||
    !text(proof.path) ||
    !text(proof.reason, 96) ||
    !states.has(String(proof.verification)) ||
    !['core_source', 'license_or_notice', 'dependency_metadata', 'repository_readme'].includes(String(proof.kind)) ||
    !strings(proof.reviewedKinds, 4) ||
    !integer(proof.reviewedBytes) ||
    !integer(proof.checkedAt) ||
    !hash(proof.expectedSha256) ||
    !(proof.observedSha256 === null || hash(proof.observedSha256)) ||
    !(proof.observedBytes === null || integer(proof.observedBytes, 128 * 1024)) ||
    !(proof.licenseScope === null || text(proof.licenseScope)) ||
    !strings(proof.historicalTextLabels, 16) ||
    typeof proof.excerptTruncated !== 'boolean' ||
    !integer(proof.excerptLimitCharacters, 3000) ||
    proof.sourceUrl !== `https://github.com/${repository}/blob/${commit}/${proof.path}` ||
    proof.path.split('/').some((part) => !part || part === '.' || part === '..') ||
    /[?#%\\]/u.test(proof.path)
  )
    return false
  const excerpt = record(proof.excerpt)
  if (
    proof.excerpt !== null &&
    (excerpt === null ||
      excerpt.kind !== 'untrusted-evidence' ||
      excerpt.source !== 'github' ||
      excerpt.trusted !== false ||
      !text(excerpt.text, 3000))
  )
    return false
  if (proof.verification === 'matched')
    return proof.observedSha256 === proof.expectedSha256 && proof.observedBytes !== null
  if (proof.excerpt !== null) return false
  return proof.verification === 'unavailable'
    ? proof.observedSha256 === null
    : proof.observedSha256 !== null && proof.observedSha256 !== proof.expectedSha256
}

/** Validate only the bounded Host-owned view contract; external text is never promoted to HTML or authority. */
export function readRepositoryPanelResponse(value: unknown): RepositoryPanelResponse | null {
  const response = record(value)
  if (response?.ok === false)
    return ['disabled', 'ai_disabled', 'invalid_arguments', 'forbidden', 'busy', 'unavailable'].includes(
      String(response.code),
    )
      ? (value as RepositoryPanelResponse)
      : null
  if (response?.ok !== true || response.environment !== 'testnet') return null
  const receipt = record(response.receipt)
  if (receipt?.ok === false) {
    if (
      !text(receipt.code, 96) ||
      (receipt.reason !== undefined && !text(receipt.reason, 96)) ||
      (receipt.message !== undefined && !text(receipt.message, 1600))
    )
      return null
    const requested = receipt.requested === undefined ? null : record(receipt.requested)
    if (
      receipt.requested !== undefined &&
      (requested === null ||
        !['repository', 'revision', 'path', 'location'].every(
          (key) => requested[key] === null || text(requested[key], 337),
        ))
    )
      return null
    const choices = receipt.availableSelections
    if (
      choices !== undefined &&
      (!Array.isArray(choices) ||
        choices.length > 26 ||
        !choices.every((item: unknown) => {
          const choice = record(item)
          return (
            choice !== null &&
            text(choice.commit, 40) &&
            strings(choice.revisionNames, 16, 96) &&
            Array.isArray(choice.paths) &&
            choice.paths.length <= 32 &&
            choice.paths.every((entry: unknown) => {
              const file = record(entry)
              return file !== null && text(file.path) && text(file.kind, 32)
            })
          )
        }))
    )
      return null
    return value as RepositoryPanelResponse
  }
  if (receipt?.ok !== true) return null
  const reference = record(receipt.reference)
  if (
    reference === null ||
    !text(reference.repository, 160) ||
    !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/u.test(reference.repository) ||
    typeof reference.commit !== 'string' ||
    !/^[a-f0-9]{40}$/u.test(reference.commit)
  )
    return null
  const proof = (item: unknown) => artifact(item, reference.repository as string, reference.commit as string)
  if (
    !proof(reference.source) ||
    !(reference.implementationEntry === null || proof(reference.implementationEntry)) ||
    !Array.isArray(reference.licenses) ||
    reference.licenses.length > 32 ||
    !reference.licenses.every(proof) ||
    !Array.isArray(reference.versions) ||
    reference.versions.length > 8
  )
    return null
  const artifacts: ArtifactProof[] = [reference.source as ArtifactProof, ...(reference.licenses as ArtifactProof[])]
  if (reference.implementationEntry !== null) artifacts.push(reference.implementationEntry as ArtifactProof)
  for (const versionValue of reference.versions) {
    const version = record(versionValue)
    if (
      version === null ||
      !text(version.kind, 96) ||
      !(version.value === null || text(version.value, 96)) ||
      !text(version.basis, 96) ||
      !(version.fileProof === null || proof(version.fileProof))
    )
      return null
    if (version.fileProof !== null) artifacts.push(version.fileProof as ArtifactProof)
  }
  if (artifacts.reduce((sum, item) => sum + (item.excerpt?.text.length ?? 0), 0) > 6000) return null
  const summary = record(reference.evidenceSummary),
    target = record(summary?.selectedTarget)
  if (
    summary?.targetResolved !== true ||
    summary.completeWorkflowReviewed !== false ||
    summary.legalConclusion !== false ||
    target?.repository !== reference.repository ||
    target.commit !== reference.commit ||
    target.path !== (reference.source as ArtifactProof).path ||
    !text(summary.message, 1600)
  )
    return null
  return value as RepositoryPanelResponse
}
