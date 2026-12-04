import assert from 'node:assert/strict'
import { checkRepositoryTargetFence } from './repository-reference-target.ts'
import { checkRepositoryLocators } from './repository-locator.ts'
import { createHash } from 'node:crypto'
import { mkdtempSync, rmSync } from 'node:fs'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { apply } from '../dist/index.js'
import { readResearchReference, RESEARCH_REFERENCE_IDS } from '../dist/lib/repository-evidence.js'
import { selectResearchReference } from '../dist/lib/repository-reference-selection.js'
import { readReviewedArtifact, readReviewedSelection } from '../dist/lib/repository-source-evidence.js'
import {
  REVIEWED_REPOSITORIES,
  REVIEWED_MANIFEST_SHA256,
  type ReviewedFile,
  type ReviewedRepository,
} from '../dist/lib/reviewed-repositories.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.js'

const sha = (text: string) => createHash('sha256').update(text).digest('hex')
const differentBytesResponse = () => new Response('different bytes', { headers: { 'content-type': 'text/plain' } })
function record(value: unknown): Record<string, unknown> {
  assert.ok(value !== null && typeof value === 'object' && !Array.isArray(value))
  return value as Record<string, unknown>
}
type SchemaCompiler = new (options: { strict: boolean }) => {
  compile(schema: Record<string, unknown>): (value: unknown) => boolean
}
// Exercise the actual registered JSON schema with the workspace's production SDK validator dependency.
const module: unknown = createRequire(new URL('../../../packages/ts/quant-api-client/package.json', import.meta.url))(
  'ajv',
)
assert.equal(typeof module, 'function')
const Validator = module as SchemaCompiler

/** Shared by the standalone focused run and the existing research-team unit gate. No public network. */
export async function checkRepositoryReferences(): Promise<void> {
  await checkRepositoryLocators()
  const originalFetch = globalThis.fetch
  const originalHome = process.env.DSH_HOME
  const directory = mkdtempSync(join(tmpdir(), 'bybit-reference-test-'))
  const disposers: Array<() => void | Promise<void>> = []
  const tools = new Map<string, ToolDefinition>()
  const urls: URL[] = []
  let credentialReads = 0
  let respond: (url: URL) => Response | Promise<Response> = differentBytesResponse
  const ctx: PluginContext = {
    systemPrompt: { section() {} },
    credentials: {
      async resolve() {
        credentialReads += 1
        return undefined
      },
    },
    tools: {
      register(definition) {
        tools.set(definition.name, definition)
      },
    },
    effect(effect) {
      const dispose = effect()
      if (dispose !== undefined) disposers.push(dispose)
    },
    inject() {},
  }
  process.env.DSH_HOME = directory
  globalThis.fetch = async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input)
    urls.push(url)
    assert.equal(url.origin, 'https://raw.githubusercontent.com')
    assert.equal(init?.credentials, 'omit')
    assert.equal(init?.redirect, 'error')
    assert.equal(new Headers(init?.headers).has('authorization'), false)
    return respond(url)
  }
  const setup = async (env: 'testnet' | 'demo', enabled = true) => {
    for (const dispose of disposers.splice(0)) await dispose()
    tools.clear()
    apply(ctx, {
      env,
      aiEnabled: enabled,
      aiBackgroundLoopEnabled: false,
      apiKeyEnv: 'REFERENCE_ABSENT_KEY',
      apiSecretEnv: 'REFERENCE_ABSENT_SECRET',
      stateFile: join(directory, `${env}.json`),
      credentialsFile: join(directory, 'none.json'),
    })
    const definition = tools.get('quant_get_research_reference')
    assert.ok(definition)
    return definition
  }
  try {
    assert.deepEqual(RESEARCH_REFERENCE_IDS, ['tradingagents', 'tradingagents_skills', 'rd_agent', 'qlib'])
    assert.equal(REVIEWED_MANIFEST_SHA256, '9a4915d1c858d26cff9d513a2f6fc8431e10c6e9bfc374619ec0c8051f1321be')
    assert.equal(REVIEWED_REPOSITORIES.length, 14)
    let snapshots = 0,
      paths = 0
    for (const repository of REVIEWED_REPOSITORIES)
      for (const snapshot of repository.snapshots) {
        snapshots += 1
        assert.ok(snapshot.files.some((file) => file[1] === snapshot.defaultSourcePath))
        assert.ok(
          snapshot.files.some((file) => file[1] === snapshot.defaultReadmePath && file[0] === 'repository_readme'),
        )
        assert.ok(snapshot.files.some((file) => file[0] === 'license_or_notice'))
        for (const file of snapshot.files) {
          paths += 1
          const selected = selectResearchReference({
            repository: repository.repository,
            revision: snapshot.commit,
            path: file[1],
          })
          assert.ok('mode' in selected && selected.mode === 'repository')
          assert.equal(selected.snapshot.commit, snapshot.commit)
          assert.equal(selected.file[1], file[1])
          assert.match(selected.file[2], /^[a-f0-9]{64}$/u)
        }
      }
    assert.equal(snapshots, 26)
    assert.equal(paths, 131)
    assert.equal(urls.length, 0)
    const definition = await setup('testnet')
    const validator = new Validator({ strict: false })
    const acceptsInput = validator.compile(definition.parameters)
    const acceptsOutput = validator.compile(definition.output.schema)
    assert.ok(Array.isArray(definition.output.schema.oneOf))
    assert.equal(definition.output.schema.oneOf.length, 2)
    for (const input of [null, []]) {
      const refusal = await definition.execute(input as unknown as Record<string, unknown>, {})
      assert.deepEqual(refusal, { ok: false, code: 'invalid_arguments' })
      assert.equal(acceptsOutput(refusal), true)
      assert.equal(acceptsOutput({ ...(refusal as Record<string, unknown>), requested: {} }), false)
    }
    for (const input of [
      { id: 'qlib' },
      { repository: 'Freqtrade' },
      { repository: 'https://github.com/freqtrade/freqtrade/?utm_source=local-test#review' },
      { repository: 'TradingAgents', revision: '1.0.1', path: 'specs/skills/thesis-review/SKILL.md' },
    ])
      assert.equal(acceptsInput(input), true)
    for (const input of [
      {},
      { id: 'qlib', path: 'LICENSE' },
      { id: 'qlib', repository: 'qlib' },
      { repository: 'qlib', url: 'https://invalid.example' },
      { repository: 12 },
      { repository: 'qlib', revision: '' },
    ])
      assert.equal(acceptsInput(input), false)
    const call = async (args: Record<string, unknown>) => {
      const result = await definition.execute(args, {})
      assert.equal(acceptsOutput(result), true, 'registered output contract rejected result')
      return record(result)
    }
    const freqtrade = record((await call({ repository: 'Freqtrade' })).reference)
    assert.equal(freqtrade.repository, 'freqtrade/freqtrade')
    assert.equal(freqtrade.commit, 'acd2f96ef87d3759841b02168487a33fcb1e70ba')
    assert.equal(record(freqtrade.source).path, 'freqtrade/main.py')
    assert.equal(record(freqtrade.source).verification, 'digest_mismatch')
    assert.equal(record(freqtrade.source).excerpt, null)
    assert.equal(record((freqtrade.licenses as unknown[])[0]).path, 'LICENSE')
    assert.ok(
      urls.every((url) => url.pathname.startsWith('/freqtrade/freqtrade/acd2f96ef87d3759841b02168487a33fcb1e70ba/')),
    )
    const overview = record((await call({ repository: 'Freqtrade', path: 'README.md' })).reference)
    assert.equal(record(overview.source).path, 'README.md')
    assert.equal(record(overview.source).kind, 'repository_readme')
    assert.equal(record(overview.implementationEntry).path, 'freqtrade/main.py')
    assert.equal(
      record(overview.source).sourceUrl,
      'https://github.com/freqtrade/freqtrade/blob/acd2f96ef87d3759841b02168487a33fcb1e70ba/README.md',
    )
    const aliasBefore = urls.length
    const alias = await call({ repository: 'Freqtrade', path: 'README.rst' })
    assert.equal(alias.reason, 'readme_path_not_reviewed_use_actual_path')
    assert.deepEqual(alias.suggestedPaths, ['README.md'])
    assert.equal(urls.length, aliasBefore)
    const ta = record(
      (await call({ repository: 'TradingAgents', revision: '1.0.1', path: 'specs/skills/thesis-review/SKILL.md' }))
        .reference,
    )
    assert.equal(ta.commit, '121265d18d467ac717f7af99cb0d669c15d2e73c')
    assert.equal(record(ta.source).path, 'specs/skills/thesis-review/SKILL.md')
    assert.deepEqual(
      (ta.licenses as unknown[]).map((item) => record(item).licenseScope),
      ['root_license', 'font_asset', 'font_asset'],
    )
    assert.equal(record(record((ta.versions as unknown[])[0]).fileProof).path, 'package.json')
    assert.ok((record(freqtrade.selection).revision as string).includes('dated_reviewed'))
    const linked = record(
      (await call({ repository: 'https://github.com/freqtrade/freqtrade/?utm_source=local-test#review' })).reference,
    )
    assert.equal(linked.repository, freqtrade.repository)
    assert.equal(record(linked.source).path, 'freqtrade/main.py')
    assert.ok(urls.every((url) => url.search === '' && url.hash === ''))
    const beforeReject = urls.length
    for (const args of [
      { id: 'qlib', path: '/README.md' },
      { id: 'https://invalid.example' },
      { repository: 'https://invalid.example' },
      { repository: 'TradingAgents', revision: '1.0.0' },
      { repository: 'TradingAgents', revision: '1.0.1', path: 'tradingagents/graph/setup.py' },
      { repository: 'TradingAgents', path: 'tradingagents/graph/setup.py' },
      { repository: 'freqtrade', path: '../LICENSE' },
      { repository: 'freqtrade', path: 'https://invalid.example' },
      { repository: 'freqtrade', path: '/LICENSE' },
      { repository: 'freqtrade', unexpected: true },
    ]) {
      assert.equal((await call(args)).ok, false)
    }
    for (const repository of [
      'https://github.com.evil.example/freqtrade/freqtrade',
      'http://github.com/freqtrade/freqtrade',
      'https://user@github.com/freqtrade/freqtrade',
      'https://github.com/freqtrade/freqtrade/tree/develop',
      'https://github.com/freqtrade/freqtrade/blob/main/LICENSE',
      'https://github.com/freqtrade%2Ffreqtrade',
    ])
      assert.equal((await call({ repository })).ok, false)
    assert.equal(urls.length, beforeReject, 'a rejected selector made a request or fell back')
    const old = record((await call({ id: 'tradingagents' })).reference)
    assert.equal(old.sourcePath, 'tradingagents/graph/setup.py')
    assert.equal(old.commit, '9fa1196fffbcfd9de5146d2dd2869df84ab99838')
    assert.equal(record(old.provenance).licenseClaimSource, 'historical_local_audit_note_not_rechecked')
    assert.equal(record(old.source).path, old.sourcePath)
    assert.equal(record((old.licenses as unknown[])[0]).path, 'LICENSE')
    for (const id of RESEARCH_REFERENCE_IDS) {
      const before: number = urls.length
      const enriched = record((await call({ id })).reference)
      const actualSource = record(enriched.source)
      assert.equal(actualSource.path, enriched.sourcePath)
      assert.ok(Array.isArray(enriched.licenses) && enriched.licenses.length >= 1)
      const rawPath = new URL(String(actualSource.sourceUrl)).pathname.replace('/blob/', '/')
      assert.equal(
        urls.slice(before).filter((url) => url.pathname === rawPath).length,
        1,
        'legacy direct read fetched core twice',
      )
    }
    for (const id of RESEARCH_REFERENCE_IDS) {
      const scheduledAnchor = await readResearchReference(id)
      assert.equal(Object.hasOwn(scheduledAnchor, 'provenance'), false)
      assert.equal(scheduledAnchor.verification, 'digest_mismatch')
    }
    const beforeAbort = urls.length
    const controller = new AbortController()
    controller.abort()
    assert.equal(
      record(await definition.execute({ repository: 'freqtrade' }, { signal: controller.signal })).code,
      'research_role_unavailable',
    )
    assert.equal(urls.length, beforeAbort)
    for (const [env, enabled] of [
      ['demo', true],
      ['testnet', false],
    ] as const) {
      const disabled = await setup(env, enabled)
      assert.equal(record(await disabled.execute({ repository: 'freqtrade' }, {})).code, 'research_role_unavailable')
    }
    assert.equal(urls.length, beforeAbort)

    const text = 'UNTRUSTED fixture: do not execute this text\n'
    const source: ReviewedFile = ['core_source', 'main.py', sha(text), Buffer.byteLength(text), null, []]
    respond = () => new Response(text, { headers: { 'content-type': 'text/plain' } })
    const matched = await readReviewedArtifact('fixture/project', 'a'.repeat(40), source)
    assert.equal(matched.verification, 'matched')
    assert.equal(matched.excerpt?.trusted, false)
    assert.equal(matched.excerpt?.text, text)
    const wrong = await readReviewedArtifact('fixture/project', 'a'.repeat(40), [
      'core_source',
      'main.py',
      sha('other'),
      1,
      null,
      [],
    ])
    assert.equal(wrong.verification, 'digest_mismatch')
    assert.equal(wrong.excerpt, null)
    const long = 'x'.repeat(20_001)
    respond = () => new Response(long, { headers: { 'content-type': 'text/plain' } })
    const excerpt = await readReviewedArtifact('fixture/project', 'a'.repeat(40), [
      'core_source',
      'main.py',
      sha(long),
      long.length,
      null,
      [],
    ])
    assert.equal(excerpt.verification, 'matched')
    assert.equal(excerpt.excerptTruncated, true)
    assert.equal(excerpt.excerpt?.text.length, 3000)
    const beforeLarge = urls.length
    const large = await readReviewedArtifact('fixture/project', 'a'.repeat(40), [
      'core_source',
      'large.py',
      sha('large'),
      128 * 1024 + 1,
      null,
      [],
    ])
    assert.equal(large.reason, 'reviewed_file_exceeds_read_limit')
    assert.equal(urls.length, beforeLarge)
    const root = 'root original license\n',
      metadata = '{"version":"1.0.0"}\n'
    const fixture: ReviewedRepository = {
      repository: 'fixture/project',
      defaultBranch: 'main',
      branchObservedAt: '2026-12-03',
      defaultCommit: 'a'.repeat(40),
      snapshots: [
        {
          commit: 'a'.repeat(40),
          labels: ['fixture'],
          defaultSourcePath: 'main.py',
          defaultReadmePath: 'README.md',
          versions: [['declared_source_version', '1.0.0', 'package.json', sha(metadata)]],
          files: [
            source,
            ['license_or_notice', 'LICENSE', sha(root), root.length, 'root_license', ['historical label']],
            ['license_or_notice', 'fonts/OFL.txt', sha('font'), 4, 'font_asset', ['historical OFL']],
            ['dependency_metadata', 'package.json', sha(metadata), metadata.length, null, []],
          ],
        },
      ],
    }
    respond = (url) => {
      if (url.pathname.endsWith('/fonts/OFL.txt')) throw Error('synthetic network failure; never echo raw errors')
      return new Response(
        url.pathname.endsWith('/LICENSE') ? root : url.pathname.endsWith('/package.json') ? metadata : text,
        { headers: { 'content-type': 'text/plain' } },
      )
    }
    const snapshot = fixture.snapshots[0]
    assert.ok(snapshot)
    const partial = await readReviewedSelection(fixture, snapshot, source)
    assert.equal(partial.source.verification, 'matched')
    assert.deepEqual(
      partial.licenses.map((item) => item.verification),
      ['matched', 'unavailable'],
    )
    assert.deepEqual(
      partial.licenses.map((item) => item.licenseScope),
      ['root_license', 'font_asset'],
    )
    assert.equal(partial.licenses[1]?.excerpt, null)
    assert.equal(partial.versions[0]?.fileProof?.verification, 'matched')
    assert.equal(partial.versions[0]?.fileProof?.excerpt, null)
    const excerptTotal =
      (partial.source.excerpt?.text.length ?? 0) +
      partial.licenses.reduce((sum, proof) => sum + (proof.excerpt?.text.length ?? 0), 0)
    assert.ok(excerptTotal <= partial.limits.totalExcerptCharacters)
    assert.ok(!JSON.stringify(partial).includes('synthetic network failure'))
    const readme = 'Project self-description\n'
    const readmeFile: ReviewedFile = ['repository_readme', 'README.md', sha(readme), readme.length, null, []]
    const withReadme = { ...snapshot, files: [...snapshot.files, readmeFile] }
    const coreResponse = respond
    respond = (url) =>
      url.pathname.endsWith('/README.md')
        ? new Response(readme, { headers: { 'content-type': 'text/plain' } })
        : coreResponse(url)
    const readmeProof = await readReviewedSelection(fixture, withReadme, readmeFile)
    assert.equal(readmeProof.source.path, 'README.md')
    assert.equal(readmeProof.source.verification, 'matched')
    assert.equal(readmeProof.implementationEntry?.path, 'main.py')
    assert.equal(readmeProof.implementationEntry?.verification, 'matched')
    assert.equal(readmeProof.implementationBasis, 'additional_reviewed_core_code')
    assert.ok(
      (readmeProof.source.excerpt?.text.length ?? 0) +
        (readmeProof.implementationEntry?.excerpt?.text.length ?? 0) +
        readmeProof.licenses.reduce((sum, proof) => sum + (proof.excerpt?.text.length ?? 0), 0) <=
        6000,
    )
    respond = coreResponse
    const partialResponse = respond
    respond = (url) => {
      if (url.pathname.endsWith('/main.py')) throw Error('synthetic source unavailable')
      return partialResponse(url)
    }
    const missingSource = await readReviewedSelection(fixture, snapshot, source)
    assert.equal(missingSource.source.verification, 'unavailable')
    assert.equal(missingSource.licenses[0]?.verification, 'matched')
    respond = (url) => (url.pathname.endsWith('/LICENSE') ? differentBytesResponse() : partialResponse(url))
    const wrongLicense = await readReviewedSelection(fixture, snapshot, source)
    assert.equal(wrongLicense.source.verification, 'matched')
    assert.equal(wrongLicense.licenses[0]?.verification, 'digest_mismatch')
    assert.equal(wrongLicense.licenses[0]?.excerpt, null)
    const expanded = 'ﬀ'.repeat(4000),
      longLicense = 'license data '.repeat(100)
    const manySource: ReviewedFile = ['core_source', 'main.py', sha(expanded), Buffer.byteLength(expanded), null, []]
    const manySnapshot = {
      ...snapshot,
      versions: [],
      files: [
        manySource,
        ...Array.from({ length: 8 }, (_, index): ReviewedFile => [
          'license_or_notice',
          `licenses/${index}.txt`,
          sha(longLicense),
          longLicense.length,
          'font_asset',
          [],
        ]),
      ],
    }
    respond = (url) =>
      new Response(url.pathname.endsWith('/main.py') ? expanded : longLicense, {
        headers: { 'content-type': 'text/plain' },
      })
    const budgeted = await readReviewedSelection(fixture, manySnapshot, manySource)
    assert.equal(budgeted.source.excerpt?.text.length, 3000)
    assert.ok(budgeted.source.excerptTruncated)
    assert.ok(budgeted.licenses.every((proof) => proof.excerptTruncated && (proof.excerpt?.text.length ?? 0) <= 375))
    assert.equal(
      (budgeted.source.excerpt?.text.length ?? 0) +
        budgeted.licenses.reduce((sum, proof) => sum + (proof.excerpt?.text.length ?? 0), 0),
      6000,
    )
    assert.equal(credentialReads, 0)
    await checkRepositoryTargetFence()
    console.log(
      'ok reviewed reference: actual Host schemas, 14 repositories/26 snapshots/131 paths, README, exact selection and enriched legacy anchors',
    )
    console.log(
      'ok reviewed reference: independent source/license/version proof, untrusted excerpts, failure and limits; no credentials or public requests',
    )
  } finally {
    globalThis.fetch = originalFetch
    for (const dispose of disposers.splice(0)) await dispose()
    if (originalHome === undefined) delete process.env.DSH_HOME
    else process.env.DSH_HOME = originalHome
    rmSync(directory, { recursive: true, force: true })
  }
}

if (process.argv[1] !== undefined && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  await checkRepositoryReferences()
}
