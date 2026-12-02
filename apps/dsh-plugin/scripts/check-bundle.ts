#!/usr/bin/env node
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync } from 'node:fs'
import { resolve, join } from 'node:path'
import { tmpdir } from 'node:os'
import { spawnSync } from 'node:child_process'
import { pnpmEnvironment } from './pnpm-environment.ts'
import { bundleFiles, inspectBundleArchive, validateBundleManifest } from './bundle-archive.ts'
import { checkInstalledCommands } from './bundle-operator-smoke.ts'

const [mode, archivePath, ...rest] = process.argv.slice(2)
if (mode !== undefined) {
  if (mode !== '--archive' || !archivePath || rest.length > 0) throw new Error('Usage: bundle:check [--archive FILE]')
  const version = inspectBundleArchive(resolve(archivePath))
  console.log(`Bybit Quant Bundle ${version}: packaged metadata, Host/Client entries and patch verified`)
  process.exit(0)
}

const root = resolve(decodeURIComponent(new URL('..', import.meta.url).pathname))
const manifest = JSON.parse(readFileSync(resolve(root, 'package.json'), 'utf8'))
for (const version of Object.values(manifest.dependencies ?? {})) {
  if (typeof version === 'string' && version.startsWith('workspace:'))
    throw new Error('runtime bundle dependencies must not use workspace protocol')
}
validateBundleManifest(manifest)
for (const file of bundleFiles) {
  if (!existsSync(resolve(root, file))) throw new Error(`missing bundle artifact: ${file}`)
}
for (const locale of ['en', 'zh']) {
  const dictionary = JSON.parse(readFileSync(resolve(root, `locale/${locale}.json`), 'utf8')) as {
    meta?: { detail?: unknown; description?: unknown }
  }
  const detail = dictionary.meta?.detail
  if (typeof detail !== 'string' || detail !== 'docs/DETAIL.md') {
    throw new Error(`locale/${locale}.json meta.detail must be docs/DETAIL.md`)
  }
  if (!existsSync(resolve(root, detail))) throw new Error(`locale/${locale}.json detail target is missing: ${detail}`)
  const description = dictionary.meta?.description
  if (typeof description !== 'string') throw new Error(`locale/${locale}.json meta.description must be a string`)
  const requiredCopy =
    locale === 'zh'
      ? ['默认关闭', '模拟决策循环', '不支持向交易所提交订单']
      : ['opt-in background AI loop', 'simulated decisions', 'order submission is currently unavailable']
  for (const phrase of requiredCopy) {
    if (!description.toLowerCase().includes(phrase.toLowerCase())) {
      throw new Error(`locale/${locale}.json meta.description must include “${phrase}”`)
    }
  }
}
const patch = readFileSync(resolve(root, 'cordis.patch.yml'), 'utf8')
if (!patch.includes(`name: '${manifest.name}'`)) throw new Error('cordis.patch.yml does not insert the Host plugin row')
if (patch.includes('apiKey:') || patch.includes('apiSecret:'))
  throw new Error('bundle patch must not contain credentials')
console.log('bundle metadata, Host/Client entries, patch and credential boundary: ok')

// Exercise pnpm's published manifest and import the extracted archive without workspace modules.
const isolated = mkdtempSync(join(tmpdir(), 'bybit-bundle-'))
try {
  const pack = spawnSync('pnpm', ['pack', '--pack-destination', isolated], {
    cwd: root,
    encoding: 'utf8',
    env: pnpmEnvironment(),
  })
  if (pack.status !== 0) throw new Error(`bundle pack failed: ${pack.stderr}`)
  const archive = readdirSync(isolated).find((file) => file.endsWith('.tgz'))
  if (!archive) throw new Error('bundle pack archive is missing')
  const archiveFile = join(isolated, archive)
  inspectBundleArchive(archiveFile)
  const extract = spawnSync('tar', ['-xzf', archiveFile, '-C', isolated], { encoding: 'utf8' })
  if (extract.status !== 0) throw new Error(`bundle extraction failed: ${extract.stderr}`)
  const scope = join(isolated, 'node_modules', '@bybit-quant')
  mkdirSync(scope, { recursive: true })
  const packedRoot = join(scope, 'dsh-plugin')
  renameSync(join(isolated, 'package'), packedRoot)
  checkInstalledCommands(packedRoot, isolated)
  console.log('installed OAuth, credentials, backup/restore and sandbox commands: ok')
  const packed = JSON.parse(readFileSync(join(packedRoot, 'package.json'), 'utf8')) as {
    dependencies?: Record<string, string>
  }
  if (Object.keys(packed.dependencies ?? {}).length !== 0)
    throw new Error('Host dist must not require external runtime dependencies')
  const parserNotice = readFileSync(join(packedRoot, 'docs/LICENSE-parse-xml.txt'), 'utf8')
  if (!parserNotice.startsWith('ISC License\n')) throw new Error('packed XML parser license notice is invalid')
  for (const locale of ['en', 'zh']) {
    const dictionary = JSON.parse(readFileSync(join(packedRoot, `locale/${locale}.json`), 'utf8')) as {
      meta?: { description?: unknown }
    }
    const description = dictionary.meta?.description
    if (
      typeof description !== 'string' ||
      description.includes('gated live orders') ||
      description.includes('实盘下单')
    ) {
      throw new Error(`packed locale/${locale}.json contains a stale or invalid order-availability claim`)
    }
  }
  const distFiles = readdirSync(join(packedRoot, 'dist'), { recursive: true })
    .filter((file): file is string => typeof file === 'string' && file.endsWith('.js'))
    .map((file) => join(packedRoot, 'dist', file))
  const forbiddenMutation = [
    '/v5/order/create',
    '/v5/order/cancel',
    '/v5/order/cancel-all',
    'createOrder',
    'cancelOrder',
    'cancelAll',
    'signedRequest',
  ]
  for (const file of distFiles) {
    const source = readFileSync(file, 'utf8')
    for (const marker of forbiddenMutation) {
      if (source.includes(marker))
        throw new Error(`packed Host contains forbidden exchange mutation marker ${marker}: ${file}`)
    }
  }
  console.log(`packed Host mutation scan: ${distFiles.length} JavaScript files, no exchange writer markers`)
  const importProbe = `
    import { apply } from './dist/index.js'
    import { createProductSkillProvider, PRODUCT_SKILL_NAMES } from './dist/lib/product-skills.js'
    if (typeof apply !== 'function') throw new Error('Host apply is unavailable')
    const provider = createProductSkillProvider(new URL('./skills/', import.meta.url))
    const catalog = await provider.list({})
    if (catalog.length !== PRODUCT_SKILL_NAMES.length) throw new Error('packed Skill catalog is incomplete')
    for (const candidate of catalog) {
      const loaded = await provider.get(candidate, {})
      if (!loaded?.content || Object.hasOwn(candidate, 'content')) throw new Error('packed Skill loader leaked or omitted a body')
    }
  `
  const result = spawnSync(process.execPath, ['--input-type=module', '-e', importProbe], {
    cwd: packedRoot,
    encoding: 'utf8',
    env: { ...process.env, NODE_PATH: '' },
  })
  if (result.status !== 0) throw new Error(`isolated bundle import failed: ${result.stderr}`)
  console.log('isolated packed Host import and packaged Skill metadata and bodies: ok')
} finally {
  rmSync(isolated, { recursive: true, force: true })
}
