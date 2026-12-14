/** Real archive/scanner regressions; no network, engine or account is used. */
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  buildCiArtifacts,
  checkBundleGuides,
  scanArtifacts,
  unpackArtifact,
  pullRequestCheckoutKind,
  validateRuntimeRequirements,
} from './ci-artifacts.ts'

const directory = mkdtempSync(join(tmpdir(), 'bq-ci-artifact-test-'))
try {
  const guides = join(directory, 'guides')
  mkdirSync(guides)
  const checkGuides = () => checkBundleGuides(guides, '1.2.3', '0.4.1')
  const english = join(guides, 'README.md')
  const chinese = join(guides, 'README.zh-CN.md')
  writeFileSync(english, '# Plugin\n\nBundle 1.2.3 · Python engine 0.4.1\nPrevious engine 0.4.0\n')
  assert.throws(checkGuides, /README\.zh-CN\.md/u)
  writeFileSync(chinese, '# 插件\r\n\r\nBundle 1.2.3 · Python 引擎 0.4.1\r\n')
  checkGuides()
  writeFileSync(chinese, 'Bundle 1.2.3 · Python 引擎 0.4.0\n\n升级至 Python 引擎 0.4.1\n')
  assert.throws(checkGuides, /README\.zh-CN\.md version mismatch/u)
  writeFileSync(english, 'Bundle 1.2.2 · Python engine 0.4.1\n')
  assert.throws(checkGuides, /README\.md version mismatch/u)
  assert.throws(() => buildCiArtifacts(directory), /must not exist/u)
  assert.throws(
    () => buildCiArtifacts(fileURLToPath(new URL('../artifact-output-must-not-be-created', import.meta.url))),
    /outside the checkout/u,
  )
  // Independent bare objects/config only; no outer Git environment, shared worktree or index.
  const graph = join(directory, 'graph.git')
  const gitEnvironment = Object.fromEntries(Object.entries(process.env).filter(([name]) => !name.startsWith('GIT_')))
  Object.assign(gitEnvironment, {
    GIT_CONFIG_NOSYSTEM: '1',
    GIT_CONFIG_GLOBAL: '/dev/null',
    GIT_AUTHOR_NAME: 'Artifact Fixture',
    GIT_COMMITTER_NAME: 'Artifact Fixture',
    GIT_AUTHOR_EMAIL: 'fixture@example.invalid',
    GIT_COMMITTER_EMAIL: 'fixture@example.invalid',
    GIT_AUTHOR_DATE: '2000-01-01T00:00:00Z',
    GIT_COMMITTER_DATE: '2000-01-01T00:00:00Z',
  })
  const git = (args: string[], input?: string) => {
    const result = spawnSync('git', args, {
      encoding: 'utf8',
      env: gitEnvironment,
      ...(input === undefined ? {} : { input }),
    })
    assert.equal(result.status, 0, 'independent Git graph operation failed')
    return result.stdout.trim()
  }
  git(['init', '--bare', '--quiet', graph])
  const tree = git(['--git-dir', graph, 'mktree'], '')
  const commit = (name: string, ...parents: string[]) =>
    git(['--git-dir', graph, 'commit-tree', tree, ...parents.flatMap((parent) => ['-p', parent]), '-m', name])
  const ancestor = commit('ancestor')
  const base = commit('base', ancestor),
    head = commit('head', ancestor)
  const otherBase = commit('other-base', ancestor),
    otherHead = commit('other-head', ancestor)
  const readKind = (checkout: string, eventBase = base, eventHead = head) => {
    const actualParents = git(['--git-dir', graph, 'rev-list', '--parents', '-n', '1', checkout]).split(' ').slice(1)
    return pullRequestCheckoutKind(checkout, actualParents, eventBase, eventHead)
  }
  assert.equal(readKind(head), 'pull_request_head')
  assert.equal(readKind(commit('valid-merge', base, head)), 'pull_request_merge')
  for (const checkout of [
    commit('wrong-base', otherBase, head),
    commit('reversed', head, base),
    commit('wrong-head', base, otherHead),
    commit('octopus', base, head, otherBase),
    commit('single-parent', head),
    ancestor,
  ])
    assert.throws(() => readKind(checkout), /merge parents must match event base then head/u)
  const matchingMerge = commit('event-mismatch', base, head)
  assert.throws(() => readKind(matchingMerge, otherBase), /merge parents must match/u)
  assert.throws(() => readKind(matchingMerge, base, otherHead), /merge parents must match/u)
  const source = join(directory, 'source')
  mkdirSync(join(source, 'package/docs'), { recursive: true })
  writeFileSync(join(source, 'package/docs/ordinary.md'), 'Ordinary public documentation.\n')
  const pack = (filename: string, ...members: string[]) => {
    const archive = join(directory, filename)
    assert.equal(spawnSync('tar', ['-czf', archive, '-C', source, ...members]).status, 0)
    return archive
  }
  const normal = pack('normal.tgz', 'package/docs/ordinary.md')
  assert.deepEqual(unpackArtifact(normal, join(directory, 'normal'), 'bundle'), ['package/docs/ordinary.md'])
  writeFileSync(join(source, 'package/.env'), 'PUBLIC_FIXTURE_ONLY=true\n')
  assert.throws(
    () => unpackArtifact(pack('forbidden.tgz', 'package/.env'), join(directory, 'forbidden'), 'bundle'),
    /Unsafe archive member/u,
  )
  symlinkSync('ordinary.md', join(source, 'package/docs/link.md'))
  assert.throws(
    () => unpackArtifact(pack('link.tgz', 'package/docs/link.md'), join(directory, 'link'), 'bundle'),
    /regular files or directories/u,
  )
  const hash = 'a'.repeat(64)
  assert.doesNotThrow(() => validateRuntimeRequirements(`fsspec==2026.6.0 --hash=sha256:${hash}\n`))
  const runtime = spawnSync(
    'uv',
    [
      'export',
      '--project',
      'python',
      '--offline',
      '--locked',
      '--no-dev',
      '--no-emit-workspace',
      '--no-header',
      '--no-annotate',
      '--format',
      'requirements.txt',
    ],
    { cwd: fileURLToPath(new URL('..', import.meta.url)), encoding: 'utf8' },
  )
  assert.equal(runtime.status, 0, 'locked base runtime export failed')
  validateRuntimeRequirements(runtime.stdout)
  // Frozen selector evidence includes this module even without the optional research extras.
  assert.match(runtime.stdout.replace(/\\\r?\n[ \t]*/gu, ' '), /^six==1\.17\.0\s+--hash=sha256:[a-f0-9]{64}/mu)
  for (const invalid of [
    'fsspec>=2026.6.0',
    `bybit-quant-data==0.1.1 --hash=sha256:${hash}`,
    `package @ https://example.invalid/package.whl --hash=sha256:${hash}`,
    `-e /tmp/local-project --hash=sha256:${hash}`,
    'fsspec==2026.6.0',
    '',
  ])
    assert.throws(() => validateRuntimeRequirements(invalid), /runtime requirements|Runtime requirements/u)
  scanArtifacts(join(directory, 'normal'))
  const secret = join(directory, 'synthetic-secret')
  mkdirSync(secret)
  // Generated, unusable fixture data; never emit its value or a scanner diagnostic containing it.
  writeFileSync(join(secret, 'payload.txt'), `example_token = "${'ghp_' + randomBytes(18).toString('hex')}"\n`)
  assert.throws(() => scanArtifacts(secret), /gitleaks failed/u)
  console.log(
    'ok CI artifacts: ordered PR base/head Git graph, fresh output, allowed archives, path/link rejection, actual expanded secret scan',
  )
} finally {
  rmSync(directory, { recursive: true, force: true })
}
