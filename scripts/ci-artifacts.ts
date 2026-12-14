/** Build and inspect the finite CI download set. This command never publishes or starts an engine. */
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import {
  copyFileSync,
  existsSync,
  lstatSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { inspectBundleArchive } from '../apps/dsh-plugin/scripts/bundle-archive.ts'
import { pnpmEnvironment } from '../apps/dsh-plugin/scripts/pnpm-environment.ts'

const root = fileURLToPath(new URL('..', import.meta.url))
const projects = ['data', 'engine', 'execution', 'portfolio', 'risk', 'strategies'] as const
const bundleRoots = new Set(['dist', 'docs', 'skills', 'scripts'])
const bundleFiles = new Set([
  'package.json',
  'cordis.patch.yml',
  'README.md',
  'README.zh-CN.md',
  'LICENSE',
  'icon.svg',
  'locale/en.json',
  'locale/zh.json',
])
type Product = { name: string; version: string }
type FileReceipt = { filename: string; sha256: string; bytes: number; product?: Product; kind: string }

function run(command: string, args: string[], cwd = root, quiet = false): string {
  const result = spawnSync(command, args, {
    cwd,
    encoding: 'utf8',
    maxBuffer: 32 * 1024 * 1024,
    env:
      command === 'pnpm'
        ? pnpmEnvironment()
        : command === 'git'
          ? Object.fromEntries(Object.entries(process.env).filter(([name]) => !name.startsWith('GIT_')))
          : process.env,
  })
  // Never emit scanner output: even a scanner that ignores --redact cannot reveal input contents.
  if (result.status !== 0) {
    if (!quiet) process.stderr.write(result.stdout + result.stderr)
    throw new Error(`${command} failed (${result.status ?? 'could not start'})`)
  }
  if (!quiet && result.stderr) process.stderr.write(result.stderr)
  return result.stdout
}
function object(value: unknown): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new Error('Invalid metadata object')
  return value as Record<string, unknown>
}
function product(value: unknown): Product {
  const fields = object(value)
  if (
    typeof fields.name !== 'string' ||
    typeof fields.version !== 'string' ||
    !/^[0-9]+(?:\.[0-9A-Za-z+-]+)*$/u.test(fields.version)
  )
    throw new Error('Invalid product identity')
  return { name: fields.name, version: fields.version }
}
function safeMember(name: string): string {
  const path = name.endsWith('/') ? name.slice(0, -1) : name
  if (
    !/^[A-Za-z0-9_@+./-]+$/u.test(path) ||
    isAbsolute(path) ||
    path.split('/').some((part) => part === '' || part.startsWith('.'))
  )
    throw new Error('Unsafe archive member')
  return path
}

/** Validate every member before extraction; no link can redirect a later member outside the scan directory. */
export function unpackArtifact(
  archive: string,
  destination: string,
  kind: 'bundle' | 'wheel',
  wheelRoot?: string,
): string[] {
  const bundle = kind === 'bundle'
  const names = run(bundle ? 'tar' : 'unzip', bundle ? ['-tzf', archive] : ['-Z1', archive], root, true)
    .trimEnd()
    .split('\n')
  if (new Set(names).size !== names.length || names.length === 0) throw new Error('Duplicate or empty archive members')
  for (const name of names) {
    const path = safeMember(name)
    if (bundle) {
      const file = path.replace(/^package\//u, '')
      if (!path.startsWith('package/') || (!bundleFiles.has(file) && !bundleRoots.has(file.split('/')[0] ?? '')))
        throw new Error('Bundle member is outside the allowed package files')
    } else if (
      !wheelRoot ||
      (!path.startsWith(`${wheelRoot}/`) && !new RegExp(`^bybit_${wheelRoot}-[^/]+\\.dist-info(?:/|$)`, 'u').test(path))
    )
      throw new Error('Wheel member is outside its package or metadata')
  }
  const details = run(bundle ? 'tar' : 'unzip', bundle ? ['-tvzf', archive] : ['-Z', '-l', archive], root, true)
    .split('\n')
    .filter((line) => /^[dl?-][rwxstST-]{9}/u.test(line))
  // Hatchling metadata ZIP entries omit POSIX file-type bits (zipinfo '?'); unzip writes regular files.
  if (
    details.length !== names.length ||
    details.some((line) => !line.startsWith('-') && !line.startsWith('d') && !(!bundle && line.startsWith('?')))
  )
    throw new Error('Archive members must be regular files or directories')
  mkdirSync(destination, { mode: 0o700 })
  run(
    bundle ? 'tar' : 'unzip',
    bundle ? ['-xzf', archive, '-C', destination] : ['-q', archive, '-d', destination],
    root,
    true,
  )
  for (const name of names) {
    const stat = lstatSync(join(destination, name))
    if (!stat.isFile() && !stat.isDirectory()) throw new Error('Extracted member is not a regular file or directory')
  }
  return names
}

/** Scan expanded payloads, not opaque archives. An explicit default config prevents local allow-list overrides. */
export function scanArtifacts(directory: string): void {
  const config = mkdtempSync(join(tmpdir(), 'bq-artifact-scan-'))
  try {
    writeFileSync(join(config, 'gitleaks.toml'), '[extend]\nuseDefault = true\n', { mode: 0o600 })
    writeFileSync(join(config, 'ignore'), '', { mode: 0o600 })
    run(
      'gitleaks',
      [
        'dir',
        directory,
        '--redact',
        '--no-banner',
        '--no-color',
        '--ignore-gitleaks-allow',
        '--max-target-megabytes',
        '0',
        '--config',
        join(config, 'gitleaks.toml'),
        '--gitleaks-ignore-path',
        join(config, 'ignore'),
      ],
      config,
      true,
    )
  } finally {
    rmSync(config, { recursive: true, force: true })
  }
}
function receipt(path: string, kind: string, identity?: Product): FileReceipt {
  const stat = lstatSync(path)
  if (!stat.isFile() || stat.size === 0) throw new Error('Artifact must be a non-empty regular file')
  return {
    filename: basename(path),
    kind,
    bytes: stat.size,
    sha256: createHash('sha256').update(readFileSync(path)).digest('hex'),
    ...(identity ? { product: identity } : {}),
  }
}
function git(...args: string[]): string {
  return run('git', args, root, true).trim()
}
/** PR merge identity is the actual ordered base/head pair; a direct head checkout is explicit. */
export function pullRequestCheckoutKind(checkout: string, parents: readonly string[], base: string, head: string) {
  if (checkout === head) return 'pull_request_head'
  if (parents.length !== 2 || parents[0] !== base || parents[1] !== head)
    throw new Error('Pull request merge parents must match event base then head')
  return 'pull_request_merge'
}
function sourceMetadata() {
  const checkoutCommit = git('rev-parse', 'HEAD')
  const tree = git('rev-parse', 'HEAD^{tree}')
  const parents = git('rev-list', '--parents', '-n', '1', 'HEAD').split(' ').slice(1)
  if (!/^[a-f0-9]{40}$/u.test(checkoutCommit) || !/^[a-f0-9]{40}$/u.test(tree))
    throw new Error('Invalid checkout revision')
  const source = {
    checkout_commit: checkoutCommit,
    checkout_tree: tree,
    checkout_parents: parents,
    dirty: git('status', '--porcelain', '--untracked-files=normal') !== '',
  }
  if (process.env.GITHUB_ACTIONS !== 'true') return { ...source, checkout_kind: 'local' }
  if (process.env.GITHUB_SHA !== checkoutCommit) throw new Error('GitHub SHA disagrees with actual checkout')
  const eventName = process.env.GITHUB_EVENT_NAME
  let checkoutKind = eventName
  let pullRequest: { number: number; head_commit: string; base_commit: string } | undefined
  if (eventName === 'pull_request') {
    if (!process.env.GITHUB_EVENT_PATH) throw new Error('Missing pull request event')
    const event = object(JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, 'utf8')) as unknown)
    const pr = object(event.pull_request)
    const head = object(pr.head).sha,
      base = object(pr.base).sha
    if (
      typeof event.number !== 'number' ||
      !Number.isSafeInteger(event.number) ||
      typeof head !== 'string' ||
      typeof base !== 'string' ||
      !/^[a-f0-9]{40}$/u.test(head) ||
      !/^[a-f0-9]{40}$/u.test(base)
    )
      throw new Error('Invalid pull request revision')
    checkoutKind = pullRequestCheckoutKind(checkoutCommit, parents, base, head)
    pullRequest = { number: event.number, head_commit: head, base_commit: base }
  }
  if (source.dirty) throw new Error('CI artifact sources must be clean')
  return {
    ...source,
    checkout_kind: checkoutKind,
    ...(pullRequest ? { pull_request: pullRequest } : {}),
    github: {
      repository: process.env.GITHUB_REPOSITORY,
      run_id: process.env.GITHUB_RUN_ID,
      run_attempt: process.env.GITHUB_RUN_ATTEMPT,
    },
  }
}
/** Accept uv's public, exact third-party pins with SHA256 hashes; reject paths, URLs and workspace packages. */
export function validateRuntimeRequirements(text: string): void {
  const records = text
    .replace(/\\\r?\n[ \t]*/gu, ' ')
    .trim()
    .split(/\r?\n/u)
    .filter((line) => line.trim() !== '')
  if (records.length === 0) throw new Error('Empty runtime requirements')
  for (const record of records) {
    const [pin, ...hashes] = record.trim().split(/\s+--hash=/u)
    const [identity, marker, ...extra] = (pin ?? '').split(/\s*;\s*/u)
    if (
      !identity ||
      !/^[a-z0-9][a-z0-9._-]*==[0-9][a-z0-9.!+_-]*$/iu.test(identity) ||
      /^bybit[-_]quant[-_]/iu.test(identity) ||
      extra.length ||
      (marker !== undefined && !/^[a-z0-9_ ."'<>=!()+-]+$/iu.test(marker)) ||
      hashes.length === 0 ||
      hashes.some((hash) => !/^sha256:[a-f0-9]{64}$/u.test(hash.trim()))
    )
      throw new Error('Runtime requirements must contain only public exact third-party pins and SHA256 hashes')
  }
}

/** The version line describes this download. Rollback notes can still mention older versions. */
export function checkBundleGuides(packageDir: string, bundleVersion: string, engineVersion: string): void {
  for (const [file, label] of [
    ['README.md', 'Python engine'],
    ['README.zh-CN.md', 'Python 引擎'],
  ] as const) {
    const guide = readFileSync(join(packageDir, file), 'utf8')
    const expected = `Bundle ${bundleVersion} · ${label} ${engineVersion}`
    if (guide.split(/\r?\n/u).find((line) => line.startsWith('Bundle ')) !== expected)
      throw new Error(`${file} version mismatch. Expected ${expected}`)
  }
}

function assertSbom(path: string): void {
  const data = readFileSync(path, 'utf8')
  const sbom = object(JSON.parse(data) as unknown)
  if (
    sbom.bomFormat !== 'CycloneDX' ||
    !Array.isArray(sbom.components) ||
    sbom.components.length === 0 ||
    data.includes(root)
  )
    throw new Error('SBOM is empty, invalid or exposes the local checkout')
}

export function buildCiArtifacts(outputArgument: string): void {
  const output = resolve(outputArgument)
  const parent = realpathSync(dirname(output))
  const relativeOutput = relative(root, join(parent, basename(output)))
  if (relativeOutput === '' || (!relativeOutput.startsWith(`..${sep}`) && !isAbsolute(relativeOutput)))
    throw new Error('Use a new output directory outside the checkout')
  if (existsSync(output)) throw new Error('Output directory must not exist')
  const source = sourceMetadata()
  // Separate work and upload trees: expanded files, logs and build intermediates are never upload inputs.
  const work = mkdtempSync(join(parent, 'bq-ci-build-'))
  mkdirSync(output, { mode: 0o700 })
  let complete = false
  try {
    run('pnpm', ['exec', 'nx', 'run', '@bybit-quant/dsh-plugin:build', '--skip-nx-cache'])
    const packed = join(work, 'packed')
    mkdirSync(packed)
    run('pnpm', ['pack', '--pack-destination', packed], join(root, 'apps/dsh-plugin'))
    const archives = readdirSync(packed)
    if (archives.length !== 1 || !archives[0]?.endsWith('.tgz')) throw new Error('Expected exactly one Bundle archive')
    const archive = join(packed, archives[0])
    const version = inspectBundleArchive(archive)
    const scan = join(work, 'expanded')
    mkdirSync(scan)
    const members = unpackArtifact(archive, join(scan, 'bundle'), 'bundle')
    const tracked = new Set(
      run('git', ['ls-files', '-z', '--', 'apps/dsh-plugin'], root, true)
        .split('\0')
        .filter(Boolean)
        .map((file) => `package/${relative('apps/dsh-plugin', file)}`),
    )
    // pnpm automatically supplies the tracked workspace LICENSE when the package has no local copy.
    const inheritedLicense = readFileSync(join(scan, 'bundle/package/LICENSE')).equals(
      readFileSync(join(root, 'LICENSE')),
    )
    if (
      members.some(
        (member) =>
          !member.startsWith('package/dist/') &&
          !tracked.has(member) &&
          !(member === 'package/LICENSE' && inheritedLicense),
      )
    )
      throw new Error('Bundle contains an untracked non-build file')
    const bundle = product(JSON.parse(readFileSync(join(scan, 'bundle/package/package.json'), 'utf8')) as unknown)
    if (bundle.version !== version || archives[0] !== `bybit-quant-dsh-plugin-${version}.tgz`)
      throw new Error('Bundle identity mismatch')
    copyFileSync(archive, join(output, archives[0]))
    const files = [receipt(join(output, archives[0]), 'dsh_bundle', bundle)]
    const wheels = join(work, 'wheels')
    mkdirSync(wheels)
    for (const name of projects)
      run('uv', [
        'build',
        '--project',
        join(root, 'python'),
        '--package',
        `bybit-quant-${name}`,
        '--wheel',
        '--no-create-gitignore',
        '--out-dir',
        wheels,
      ])
    const wheelFiles = readdirSync(wheels)
    if (wheelFiles.length !== projects.length) throw new Error('Expected exactly six workspace wheels')
    for (const name of projects) {
      const distribution = `bybit_quant_${name}`,
        module = `quant_${name}`
      const matches = wheelFiles.filter(
        (file) => file.startsWith(`${distribution}-`) && file.endsWith('-py3-none-any.whl'),
      )
      if (matches.length !== 1) throw new Error('Missing or ambiguous workspace wheel')
      const filename = matches[0]!,
        wheel = join(wheels, filename)
      const entries = unpackArtifact(wheel, join(scan, distribution), 'wheel', module)
      const metadata = entries.filter((entry) => entry.endsWith('.dist-info/METADATA'))
      if (metadata.length !== 1) throw new Error('Missing wheel metadata')
      const text = readFileSync(join(scan, distribution, metadata[0]!), 'utf8')
      const identity = product({ name: /^Name: (.+)$/mu.exec(text)?.[1], version: /^Version: (.+)$/mu.exec(text)?.[1] })
      if (
        identity.name !== `bybit-quant-${name}` ||
        filename !== `${distribution}-${identity.version}-py3-none-any.whl`
      )
        throw new Error('Wheel identity mismatch')
      if (name === 'engine') checkBundleGuides(join(scan, 'bundle/package'), bundle.version, identity.version)
      copyFileSync(wheel, join(output, filename))
      files.push(receipt(join(output, filename), 'native_workspace_wheel', identity))
    }
    run(process.execPath, [join(root, 'apps/dsh-plugin/scripts/sbom.ts'), '--output', join(output, 'sbom.cdx.json')])
    run(
      'uv',
      [
        'run',
        '--project',
        join(root, 'python'),
        '--locked',
        '--extra',
        'postgres',
        '--extra',
        'vectorbt',
        '--extra',
        'qlib',
        'python',
        join(root, 'python/packages/quant-data/scripts/sbom.py'),
      ],
      output,
    )
    for (const filename of ['sbom.cdx.json', 'sbom.python.cdx.json']) {
      assertSbom(join(output, filename))
      copyFileSync(join(output, filename), join(scan, filename))
      files.push(receipt(join(output, filename), 'cyclonedx_sbom'))
    }
    const requirements = join(output, 'native-runtime-requirements.txt')
    run('uv', [
      'export',
      '--project',
      join(root, 'python'),
      '--locked',
      '--no-dev',
      '--no-emit-workspace',
      '--no-header',
      '--no-annotate',
      '--format',
      'requirements.txt',
      '--output-file',
      requirements,
    ])
    validateRuntimeRequirements(readFileSync(requirements, 'utf8'))
    copyFileSync(requirements, join(scan, 'native-runtime-requirements.txt'))
    files.push(receipt(requirements, 'native_runtime_requirements'))
    scanArtifacts(scan)
    files.sort((a, b) => a.filename.localeCompare(b.filename))
    writeFileSync(
      join(output, 'manifest.json'),
      JSON.stringify(
        {
          schema_version: 1,
          purpose: 'ci_test_artifacts',
          source,
          files,
          scan: { engine: 'gitleaks', expanded_payloads: true, default_rules: true },
        },
        null,
        2,
      ) + '\n',
    )
    const all = [...files, receipt(join(output, 'manifest.json'), 'manifest')].sort((a, b) =>
      a.filename.localeCompare(b.filename),
    )
    writeFileSync(join(output, 'SHA256SUMS'), all.map((file) => `${file.sha256}  ${file.filename}\n`).join(''))
    const expected = [...all.map(({ filename }) => filename), 'SHA256SUMS'].sort()
    if (JSON.stringify(readdirSync(output).sort()) !== JSON.stringify(expected))
      throw new Error('Unexpected upload file')
    if (
      git('rev-parse', 'HEAD') !== source.checkout_commit ||
      (process.env.GITHUB_ACTIONS === 'true' && git('status', '--porcelain', '--untracked-files=normal') !== '')
    )
      throw new Error('Checkout changed while building the CI artifacts')
    complete = true
    console.log(`CI test artifacts verified: ${files.length} payloads plus manifest and SHA256SUMS`)
  } finally {
    rmSync(work, { recursive: true, force: true })
    if (!complete) rmSync(output, { recursive: true, force: true })
  }
}
if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const [flag, output, ...extra] = process.argv.slice(2)
  if (flag !== '--output' || !output || extra.length)
    throw new Error('Usage: node scripts/ci-artifacts.ts --output NEW_DIRECTORY')
  buildCiArtifacts(output)
}
