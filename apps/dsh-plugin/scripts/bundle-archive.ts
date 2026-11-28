/** Validate the packaged metadata before handing a local archive to DSH. */
import { spawnSync } from 'node:child_process'

export const bundleFiles = [
  'cordis.patch.yml',
  'dist/index.js',
  'dist/client.js',
  'docs/DETAIL.md',
  'locale/en.json',
  'locale/zh.json',
]

const requiredManifest: Array<[string[], string]> = [
  [['name'], '@bybit-quant/dsh-plugin'],
  [['main'], './dist/index.js'],
  [['exports', '.'], './dist/index.js'],
  [['exports', './client'], './dist/client.js'],
  [['dsh', 'bundle', 'patch'], './cordis.patch.yml'],
  [['dsh', 'client', 'platform'], 'web'],
]

function field(value: unknown, key: string): unknown {
  return typeof value === 'object' && value !== null && Object.hasOwn(value, key)
    ? (value as Record<string, unknown>)[key]
    : undefined
}

export function validateBundleManifest(manifest: unknown): string {
  for (const [path, expected] of requiredManifest) {
    if (path.reduce(field, manifest) !== expected) throw new Error(`${path.join('.')} must be ${expected}`)
  }
  const version = field(manifest, 'version')
  if (
    typeof version !== 'string' ||
    !/^\d+\.\d+\.\d+(?:-[\da-z-]+(?:\.[\da-z-]+)*)?(?:\+[\da-z-]+(?:\.[\da-z-]+)*)?$/iu.test(version)
  ) {
    throw new Error('Bundle manifest must contain a version')
  }
  return version
}

function readTar(args: string[]): string {
  const result = spawnSync('tar', args, { encoding: 'utf8', maxBuffer: 1024 * 1024, timeout: 30_000 })
  if (result.status !== 0) throw new Error('Bundle archive could not be read')
  return result.stdout
}

export function inspectBundleArchive(archive: string): string {
  const entries = readTar(['-tzf', archive]).split('\n')
  const members = ['package.json', ...bundleFiles].map((file) => `package/${file}`)
  for (const path of members) {
    if (entries.filter((entry) => entry === path).length !== 1) throw new Error(`Expected one archive entry ${path}`)
  }
  const metadata = readTar(['-tvzf', archive, ...members])
    .trimEnd()
    .split('\n')
  if (metadata.length !== members.length || metadata.some((entry) => !entry.startsWith('-'))) {
    throw new Error('Bundle archive entries must be regular files')
  }
  const manifestText = readTar(['-xOzf', archive, 'package/package.json'])
  let manifest: unknown
  try {
    manifest = JSON.parse(manifestText) as unknown
  } catch {
    throw new Error('Bundle archive manifest is not valid JSON')
  }
  const version = validateBundleManifest(manifest)
  const patch = readTar(['-xOzf', archive, 'package/cordis.patch.yml'])
  if (!patch.includes("name: '@bybit-quant/dsh-plugin'")) throw new Error('Bundle patch does not select the Host')
  return version
}
