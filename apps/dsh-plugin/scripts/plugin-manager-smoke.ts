#!/usr/bin/env node
/**
 * Disposable official DSH Plugin Manager lifecycle smoke.
 *
 * This script deliberately uses a temporary DSH_HOME and a local packed
 * artifact. It never edits a managed profile, reads credential contents, or
 * contacts an exchange. A missing DSH CLI is an explicit external blocker,
 * not a simulated pass.
 */
import { createHash } from 'node:crypto'
import { throws } from 'node:assert/strict'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { homedir, tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { spawnSync } from 'node:child_process'
import { pnpmEnvironment } from './pnpm-environment.ts'
import { smokeHost } from './plugin-manager-host-smoke.ts'
import { PRODUCT_SKILL_NAMES, PRODUCT_SKILL_PROVIDER } from '../dist/lib/product-skills.js'
import { inspectBundleArchive } from './bundle-archive.ts'
import { checkInstalledCommands } from './bundle-operator-smoke.ts'

const root = fileURLToPath(new URL('..', import.meta.url))
const packageName = '@bybit-quant/dsh-plugin'
const upgradeSkillMarker = 'Synthetic lifecycle check for the upgraded Skill body.'
const tempHome = mkdtempSync(join(tmpdir(), 'bybit-dsh-plugin-smoke-'))
const userState = join(tempHome, 'bybit-quant')
const stateFiles: Array<readonly [string, string]> = [
  ['credentials.json', '{"env":"testnet","fixture":"credentials"}'],
  ['oauth-token.json', '{"fixture":"oauth"}'],
  [
    'state.json',
    '{"version":1,"watchlist":["BTCUSDT"],"strategy":{"capitalFraction":0.01},"paper":{"trades":[{"note":"fixture"}]}}',
  ],
  ['state.json.dashboard-watchlist-testnet.json', '{"version":1,"entries":[{"category":"spot","symbol":"ETHUSDT"}]}'],
  ['research-team/394156cd-99e4-4832-bd76-79366904f281.terminal.json', '{"fixture":"research audit record"}'],
  ['research-team/latest.json', '"394156cd-99e4-4832-bd76-79366904f281"'],
  ['live/credentials.json', '{"env":"live","fixture":"credentials"}'],
  ['live/oauth-token.json', '{"fixture":"oauth-live"}'],
  ['live/state.json', '{"version":1,"paper":{"trades":[{"note":"live-fixture"}]}}'],
  [
    'live/state.json.dashboard-watchlist-live.json',
    '{"version":1,"entries":[{"category":"linear","symbol":"BTCUSDT"}]}',
  ],
]

function sha256(path: string): string {
  return createHash('sha256').update(readFileSync(path)).digest('hex')
}

function stateHashes(): Record<string, string> {
  return Object.fromEntries(stateFiles.map(([name]) => [name, sha256(join(userState, name))]))
}

function command(binary: string, args: string[], label: string): string {
  const result = spawnSync(binary, args, {
    cwd: root,
    encoding: 'utf8',
    env: { ...pnpmEnvironment(), HOME: tempHome, DSH_HOME: tempHome },
    timeout: 60_000,
  })
  if (result.status !== 0) {
    const detail = `${result.stderr ?? ''}`.trim().split('\n').slice(-3).join(' ')
    throw new Error(`${label} failed (exit ${result.status ?? 'unknown'})${detail === '' ? '' : `: ${detail}`}`)
  }
  return `${result.stdout ?? ''}`
}

function findDsh(): string | undefined {
  const candidates = [
    process.env.DSH_BIN,
    join(homedir(), 'Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh'),
    '/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh',
  ].filter((value): value is string => typeof value === 'string' && value !== '')
  for (const candidate of candidates) if (existsSync(candidate)) return candidate
  const probe = spawnSync('sh', ['-lc', 'command -v dsh'], { encoding: 'utf8' })
  const path = `${probe.stdout ?? ''}`.trim()
  return path === '' ? undefined : path
}

function packArtifact(): string {
  const suppliedArchive = process.env.DSH_BUNDLE_ARCHIVE
  if (suppliedArchive !== undefined && suppliedArchive !== '') {
    if (!existsSync(suppliedArchive)) throw new Error('DSH_BUNDLE_ARCHIVE does not exist')
    inspectBundleArchive(suppliedArchive)
    return suppliedArchive
  }
  const packedDir = mkdtempSync(join(tempHome, 'packed-'))
  const result = spawnSync('pnpm', ['pack', '--pack-destination', packedDir], {
    cwd: root,
    encoding: 'utf8',
    env: pnpmEnvironment(),
  })
  if (result.status !== 0) throw new Error(`pnpm pack failed: ${(result.stderr ?? '').trim()}`)
  const archive = readdirSync(packedDir).find((file) => file.endsWith('.tgz'))
  if (archive === undefined) throw new Error('pnpm pack produced no archive')
  return join(packedDir, archive)
}

function extractPackage(sourceArchive: string): string {
  const stage = mkdtempSync(join(tempHome, 'upgrade-stage-'))
  const extract = spawnSync('tar', ['-xzf', sourceArchive, '-C', stage], { encoding: 'utf8' })
  if (extract.status !== 0) throw new Error(`tar extract failed: ${(extract.stderr ?? '').trim()}`)
  return join(stage, 'package')
}

/** Pack a synthetic upgrade, or a deliberately invalid Bundle for rollback testing. */
function packUpgradeArtifact(
  sourceArchive: string,
  broken = false,
): { archive: string; previousVersion: string; version: string } {
  const packageDir = extractPackage(sourceArchive)
  const packageFile = join(packageDir, 'package.json')
  const manifest = JSON.parse(readFileSync(packageFile, 'utf8')) as Record<string, unknown>
  const currentVersion = manifest.version
  if (typeof currentVersion !== 'string' || !/^\d+\.\d+\.\d+$/u.test(currentVersion)) {
    throw new Error('packed Bundle has no semver version')
  }
  const parts = currentVersion.split('.')
  const major = parts[0]
  const minor = parts[1]
  const patch = Number(parts[2])
  if (
    major === undefined ||
    minor === undefined ||
    !Number.isSafeInteger(patch) ||
    patch < 0 ||
    patch > Number.MAX_SAFE_INTEGER - 2
  ) {
    throw new Error('packed Bundle version cannot be incremented safely')
  }
  const version = `${major}.${minor}.${patch + (broken ? 2 : 1)}`
  const updated: Record<string, unknown> = { ...manifest, version }
  if (broken) delete updated.dsh
  else {
    const skill = join(packageDir, 'skills', PRODUCT_SKILL_NAMES[0], 'SKILL.md')
    writeFileSync(skill, `${readFileSync(skill, 'utf8').trimEnd()}\n\n${upgradeSkillMarker}\n`)
  }
  writeFileSync(packageFile, `${JSON.stringify(updated, null, 2)}\n`)
  const packedDir = mkdtempSync(join(tempHome, 'packed-upgrade-'))
  const result = spawnSync('pnpm', ['pack', '--pack-destination', packedDir, '--dir', packageDir], {
    cwd: root,
    encoding: 'utf8',
    env: pnpmEnvironment(),
  })
  if (result.status !== 0) throw new Error(`pnpm pack upgrade failed: ${(result.stderr ?? '').trim()}`)
  const archive = readdirSync(packedDir).find((file) => file.endsWith('.tgz'))
  if (archive === undefined) throw new Error('pnpm pack upgrade produced no archive')
  return { archive: join(packedDir, archive), previousVersion: currentVersion, version }
}

function installedVersion(): string {
  const manifest = join(tempHome, 'profiles', 'sdk', 'node_modules', '@bybit-quant', 'dsh-plugin', 'package.json')
  const value = JSON.parse(readFileSync(manifest, 'utf8')) as Record<string, unknown>
  if (typeof value.version !== 'string') throw new Error('installed Bundle version is missing')
  return value.version
}

function assertStatePreserved(before: Record<string, string>, operation: string): void {
  const after = stateHashes()
  for (const [name, hash] of Object.entries(before)) {
    if (after[name] !== hash) throw new Error(`user-owned state changed after ${operation}: ${name}`)
  }
}

async function main(): Promise<void> {
  const dsh = findDsh()
  if (dsh === undefined) {
    console.error('BLOCKED: official DSH CLI was not found; set DSH_BIN to run this smoke.')
    process.exitCode = 2
    return
  }
  for (const [name, contents] of stateFiles) {
    const file = join(userState, name)
    mkdirSync(dirname(file), { recursive: true, mode: 0o700 })
    writeFileSync(file, contents, { mode: 0o600 })
  }
  const before = stateHashes()
  const archive = packArtifact()
  const upgrade = packUpgradeArtifact(archive)
  const dshVersion = command(dsh, ['--version'], 'dsh --version').trim().split('\n').at(-1) ?? 'unknown'
  command(dsh, ['plugin', '--profile', 'sdk', 'add', archive], 'plugin install')
  const installedConfig = command(dsh, ['--profile', 'sdk', '--dump-config'], 'installed profile inspection')
  if (!installedConfig.includes(packageName))
    throw new Error('official CLI reported success but the disposable profile does not select the Bundle')
  const installed = installedVersion()
  if (installed !== upgrade.previousVersion) throw new Error(`unexpected installed Bundle version: ${installed}`)
  checkInstalledCommands(join(tempHome, 'profiles', 'sdk', 'node_modules', packageName), tempHome)
  assertStatePreserved(before, 'install')
  command(dsh, ['plugin', '--profile', 'sdk', 'add', upgrade.archive], 'plugin upgrade')
  const upgradedConfig = command(dsh, ['--profile', 'sdk', '--dump-config'], 'upgraded profile inspection')
  if (!upgradedConfig.includes(packageName)) throw new Error('upgraded profile no longer selects the Bundle')
  const upgraded = installedVersion()
  if (upgraded !== upgrade.version) throw new Error(`Bundle upgrade did not install ${upgrade.version}`)
  assertStatePreserved(before, 'upgrade')
  command(dsh, ['plugin', '--profile', 'sdk', 'add', archive], 'plugin downgrade')
  const downgradedConfig = command(dsh, ['--profile', 'sdk', '--dump-config'], 'downgraded profile inspection')
  if (!downgradedConfig.includes(packageName)) throw new Error('downgraded profile no longer selects the Bundle')
  const downgraded = installedVersion()
  if (downgraded !== installed) throw new Error(`Bundle downgrade did not restore ${installed}`)
  assertStatePreserved(before, 'downgrade')
  command(dsh, ['plugin', '--profile', 'sdk', 'remove', packageName], 'plugin uninstall')
  const removedConfig = command(dsh, ['--profile', 'sdk', '--dump-config'], 'removed profile inspection')
  if (removedConfig.includes(packageName))
    throw new Error('Bundle remains selected in the disposable profile after uninstall')
  assertStatePreserved(before, 'remove')
  const broken = packUpgradeArtifact(archive, true)
  inspectBundleArchive(archive)
  inspectBundleArchive(upgrade.archive)
  throws(() => inspectBundleArchive(broken.archive), /dsh\.bundle\.patch/u)
  const hostHome = mkdtempSync(join(tempHome, 'host-'))
  cpSync(userState, join(hostHome, 'bybit-quant'), { recursive: true })
  const host = await smokeHost({
    dsh,
    home: hostHome,
    packageName,
    artifacts: [{ archive, version: installed }, upgrade, broken],
    linkedPackageDirectory: extractPackage(archive),
    statePaths: stateFiles.map(([name]) => name),
    skillProbe: { names: PRODUCT_SKILL_NAMES, provider: PRODUCT_SKILL_PROVIDER, upgradeMarker: upgradeSkillMarker },
  })
  console.log(
    JSON.stringify({
      ok: true,
      dshVersion,
      package: packageName,
      lifecycle: ['install', 'upgrade', 'downgrade', 'remove'],
      versions: { installed, upgraded, downgraded },
      selectedAfterInstall: true,
      selectedAfterUpgrade: true,
      selectedAfterDowngrade: true,
      selectedAfterUninstall: false,
      statePreserved: true,
      installedOperatorCommandsVerified: true,
      missingBundleDeclarationRejectedBeforeLocalInstall: true,
      host,
      exchangeRequests: 0,
      dshHome: '<temporary>',
    }),
  )
}

try {
  await main()
} finally {
  rmSync(tempHome, { recursive: true, force: true })
}
