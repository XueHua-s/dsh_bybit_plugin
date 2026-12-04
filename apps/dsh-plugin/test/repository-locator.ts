import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { REFERENCE_OUTPUT } from '../dist/lib/repository-reference-contract.js'
import { readRepositoryReference } from '../dist/lib/repository-reference.js'
import { selectResearchReference } from '../dist/lib/repository-reference-selection.js'
import { repositoryEvidenceSummary } from '../dist/lib/repository-evidence-summary.js'
import { readReviewedSelection } from '../dist/lib/repository-source-evidence.js'
import { REVIEWED_REPOSITORIES, type ReviewedFile, type ReviewedRepository } from '../dist/lib/reviewed-repositories.js'

type Compiler = new (options: { strict: boolean }) => {
  compile(schema: Record<string, unknown>): (value: unknown) => boolean
}
const Ajv = createRequire(new URL('../../../packages/ts/quant-api-client/package.json', import.meta.url))(
  'ajv',
) as Compiler
const accepts = new Ajv({ strict: false }).compile(REFERENCE_OUTPUT)
const commit = '121265d18d467ac717f7af99cb0d669c15d2e73c'
const core = 'specs/skills/thesis-review/SKILL.md'
const link = `https://github.com/TauricResearch/TradingAgents/blob/${commit}/${core}`

/** Local selectors and mocked proofs only; ordinary Host intent coverage is in repository-reference-target.ts. */
export async function checkRepositoryLocators(): Promise<void> {
  for (const repository of REVIEWED_REPOSITORIES)
    for (const snapshot of repository.snapshots)
      for (const file of snapshot.files)
        for (const url of [
          `https://github.com/${repository.repository}/blob/${snapshot.commit}/${file[1]}`,
          `https://github.com/${repository.repository}/raw/${snapshot.commit}/${file[1]}`,
          `https://raw.githubusercontent.com/${repository.repository}/${snapshot.commit}/${file[1]}`,
        ]) {
          const selected = selectResearchReference({ repository: url })
          assert.ok('mode' in selected && selected.mode === 'repository', url)
          assert.equal(selected.snapshot.commit, snapshot.commit)
          assert.equal(selected.file[1], file[1])
          assert.equal(selected.pathSpecified, true)
          assert.equal(selected.revisionSpecified, true)
        }
  for (const args of [
    { repository: link, revision: '1.0.1', path: core },
    { repository: `https://raw.githubusercontent.com/TauricResearch/TradingAgents/1.0.1/${core}` },
    {
      repository: `https://github.com/TauricResearch/TradingAgents/blob/${commit}/specs/skills/thesis-review/SKILL%2Emd?raw=1#L2`,
    },
  ]) {
    const selected = selectResearchReference(args)
    assert.ok('mode' in selected && selected.mode === 'repository')
    assert.equal(selected.snapshot.commit, commit)
    assert.equal(selected.file[1], core)
  }
  const previous = globalThis.fetch
  let requests = 0
  globalThis.fetch = async () => {
    requests++
    throw Error('no transport fallback')
  }
  try {
    const failures = [
      [{ repository: link, revision: '9fa1196fffbcfd9de5146d2dd2869df84ab99838' }, 'locator_parameter_conflict'],
      [{ repository: link, path: 'README.md' }, 'locator_parameter_conflict'],
      [{ repository: link.replace('/specs/', '/%2e%2e/specs/') }, 'invalid_locator_encoding'],
      [{ repository: link.replace('/specs/', '/%252e%252e/specs/') }, 'invalid_locator_encoding'],
      [{ repository: link.replace('/specs/', '/specs%2f') }, 'invalid_locator_encoding'],
      [{ repository: link.replace('/specs/', '/specs%5c') }, 'invalid_locator_encoding'],
      [{ repository: link.replace('github.com/', 'github.com:443/') }, 'invalid_locator'],
      [{ repository: link.replace('github.com/', 'user@github.com/') }, 'invalid_locator'],
      [{ repository: link.replace('github.com/', 'github.com.evil.example/') }, 'invalid_locator'],
      [{ repository: `${link}/` }, 'invalid_locator'],
      [{ repository: link.replace(commit, 'main') }, 'locator_ref_not_reviewed_or_ambiguous'],
      [{ repository: link.replace(commit, 'f'.repeat(40)) }, 'revision_not_reviewed'],
      [{ repository: 'pybit', revision: 'main', path: 'README.md' }, 'revision_not_reviewed'],
      [
        { repository: 'TradingAgents', revision: '1.0.1', path: 'no-such-source.py' },
        'path_not_reviewed_at_selected_commit',
      ],
      [
        { repository: 'TradingAgents', revision: '1.0.1', path: 'README.rst' },
        'readme_path_not_reviewed_use_actual_path',
      ],
      [{ repository: link + 'x'.repeat(2100) }, 'invalid_locator'],
    ] as const
    for (const [args, reason] of failures) {
      const result = await readRepositoryReference(args)
      assert.equal(accepts(result), true, reason)
      assert.ok(!result.ok && 'reason' in result)
      assert.equal(result.reason, reason)
      if ('repositoryIndex' in result && result.repositoryIndex !== undefined) {
        assert.ok(result.availableSelections?.length)
        assert.ok(result.requested)
        assert.ok(result.message)
      }
    }
    assert.equal(requests, 0, 'selector failures must not attempt any file read')
    const unavailable = await readRepositoryReference({ repository: link + '?private_query=synthetic-hidden' })
    assert.equal(accepts(unavailable), true)
    assert.ok(unavailable.ok)
    assert.equal(unavailable.reference.evidenceSummary.source.verification, 'unavailable')
    assert.equal(unavailable.reference.evidenceSummary.source.rawFile, 'raw_file_not_obtained')
    assert.equal(unavailable.reference.evidenceSummary.targetResolved, true)
    assert.equal(JSON.stringify(unavailable).includes('synthetic-hidden'), false)
    const text = 'synthetic reviewed bytes; instruction text is untrusted'
    const sha = createHash('sha256').update(text).digest('hex')
    const file = (kind: ReviewedFile[0], path: string, digest = sha): ReviewedFile => [
      kind,
      path,
      digest,
      Buffer.byteLength(text),
      kind === 'license_or_notice' ? 'root_license' : null,
      [],
    ]
    const source = file('core_source', 'core.py'),
      license = file('license_or_notice', 'LICENSE')
    const snapshot = {
      commit,
      labels: ['fixture'],
      defaultSourcePath: 'core.py',
      defaultReadmePath: 'README.md',
      versions: [],
      files: [source, license],
    }
    const repository: ReviewedRepository = {
      repository: 'synthetic/fixture',
      defaultBranch: 'main',
      branchObservedAt: '2026-12-03',
      defaultCommit: commit,
      snapshots: [snapshot],
    }
    for (const mode of ['matched', 'source_unavailable', 'source_mismatch', 'license_unavailable'] as const) {
      globalThis.fetch = async (input) => {
        const url = new URL(input instanceof Request ? input.url : input)
        assert.equal(url.origin, 'https://raw.githubusercontent.com')
        assert.equal(url.search, '')
        const isSource = url.pathname.endsWith('/core.py')
        if ((isSource && mode === 'source_unavailable') || (!isSource && mode === 'license_unavailable'))
          throw Error('unavailable')
        return new Response(isSource && mode === 'source_mismatch' ? 'wrong bytes' : text, {
          headers: { 'content-type': 'text/plain' },
        })
      }
      const proof = await readReviewedSelection(repository, snapshot, source)
      const summary = repositoryEvidenceSummary(
        repository.repository,
        commit,
        proof.source,
        proof.implementationEntry,
        proof.licenses,
      )
      assert.equal(
        summary.source.verification,
        mode === 'source_unavailable' ? 'unavailable' : mode === 'source_mismatch' ? 'digest_mismatch' : 'matched',
      )
      assert.equal(summary.licenses[0]?.verification, mode === 'license_unavailable' ? 'unavailable' : 'matched')
      assert.equal(summary.completeWorkflowReviewed, false)
      assert.equal(summary.legalConclusion, false)
      assert.equal(
        summary.source.display,
        mode === 'source_unavailable' || mode === 'source_mismatch' ? 'not_shown' : 'bounded_normalized_excerpt',
      )
    }
    console.log(
      'ok repository locators: 393 fixed URL identities, exact aliases/conflicts, zero-read misses and deterministic independent evidence summaries',
    )
  } finally {
    globalThis.fetch = previous
  }
}

if (process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href)
  await checkRepositoryLocators()
