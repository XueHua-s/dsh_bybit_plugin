/** Isolated checksum-backed backup and restore regression. */
import assert from 'node:assert/strict'
import { execFile, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { chmod, mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { createBackup, restoreBackup } from '../src/lib/backup.ts'
import { createStore } from '../dist/lib/state.js'

const directory = await mkdtemp(join(tmpdir(), 'bybit-quant-backup-'))
try {
  const stateFile = join(directory, 'state.json')
  const store = createStore({ file: stateFile, startingBalance: 1000 })
  store.mutate((state) => {
    state.watchlist = ['BTCUSDT']
    state.paper.trades.push({
      time: 1,
      side: 'buy',
      category: 'linear',
      symbol: 'BTCUSDT',
      qty: 0.01,
      price: 60000,
      feeUsd: 0.1,
      note: 'isolated recovery fixture',
    })
    state.ai = {
      version: 1,
      createdAt: 1,
      startEquity: 1000,
      equity: 1000,
      peakEquity: 1000,
      maxDrawdownPct: 0,
      feesPaidUsd: 0,
      dayKey: '2026-11-17',
      dayStartEquity: 1000,
      positions: {},
      decisions: [],
      equityCurve: [],
    }
    state.auditMarker = { id: 'audit-fixture-1', appendOnly: true }
  })

  const manifest = await createBackup(stateFile)
  const manifestFile = join(directory, 'state.json.bak.manifest.json')
  const expected = await readFile(stateFile)
  store.mutate((state) => {
    state.watchlist = ['ETHUSDT']
  })
  store.mutate((state) => {
    state.watchlist = ['SOLUSDT']
  })
  assert.deepEqual(await readFile(manifest.backup), expected)
  await writeFile(stateFile, '{"version":1,"paper":{}}\n')
  await restoreBackup(manifestFile)
  const restored = createStore({ file: stateFile, startingBalance: 1000 }).get()

  assert.deepEqual(restored.watchlist, ['BTCUSDT'])
  assert.equal(restored.paper.trades[0]?.symbol, 'BTCUSDT')
  assert.equal(restored.ai?.version, 1)
  assert.deepEqual(restored.auditMarker, { id: 'audit-fixture-1', appendOnly: true })
  assert.equal((await readFile(stateFile, 'utf8')).includes('isolated recovery fixture'), true)

  await writeFile(manifest.backup, 'tampered backup')
  await assert.rejects(restoreBackup(manifestFile), /backup checksum mismatch; refusing restore/)
  assert.deepEqual(await readFile(stateFile), expected)

  const cli = fileURLToPath(new URL('../dist/cli/backup.js', import.meta.url))
  const source = join(directory, 'history')
  const media = join(directory, 'backups')
  await mkdir(media)
  const slot = join(media, 'snapshot')
  const index = slot + '.manifest.json'
  const original = Buffer.from([255, 1, 0, 2])
  await writeFile(source, original)
  // This is the original, pre-upgrade v1 format and has no lease or working directory.
  await writeFile(slot, original)
  await writeFile(
    index,
    JSON.stringify({
      version: 1,
      createdAt: new Date().toISOString(),
      source,
      backup: slot,
      sha256: createHash('sha256').update(original).digest('hex'),
    }),
  )
  const failpoint = join(directory, 'kill-after-payload.cjs')
  await writeFile(
    failpoint,
    `
    const fs = require('node:fs')
    const rename = fs.renameSync
    fs.renameSync = (from, to) => {
      rename(from, to)
      if (to === process.env.BACKUP_TEST_DEST) process.kill(process.pid, 'SIGKILL')
    }
    require('node:module').syncBuiltinESMExports()
  `,
  )
  await writeFile(source, 'second snapshot')
  const killed = spawnSync(process.execPath, ['--require', failpoint, cli, 'create', source, slot], {
    env: { ...process.env, BACKUP_TEST_DEST: slot },
  })
  assert.notEqual(killed.status, 0)
  assert.deepEqual(await readFile(slot, 'utf8'), 'second snapshot')
  await restoreBackup(index)
  assert.deepEqual(await readFile(source), original)

  const other = join(directory, 'other-history')
  await writeFile(other, 'other snapshot')
  // The dead child released its lease. Both independent writers must finish with one matching v1 pair.
  await Promise.all([source, other].map((path) => promisify(execFile)(process.execPath, [cli, 'create', path, slot])))
  const selected = await restoreBackup(index)
  assert.equal(selected.backup, slot)
  assert.deepEqual(await readFile(slot), selected.source === source ? original : Buffer.from('other snapshot'))
  if (process.platform !== 'win32') {
    await chmod(media, 0o500)
    try {
      await restoreBackup(index)
    } finally {
      await chmod(media, 0o700)
    }
  }
  console.log(
    'PASS dashboard saves preserve the operator backup; v1 restore, corruption rejection, interrupted replacement, retry and concurrent writers verified',
  )
} finally {
  await rm(directory, { recursive: true, force: true })
}
