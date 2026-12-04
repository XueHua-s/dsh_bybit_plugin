import { createHash, randomUUID } from 'node:crypto'
import {
  closeSync,
  fsyncSync,
  lstatSync,
  mkdirSync,
  openSync,
  readFileSync,
  renameSync,
  rmSync,
  writeFileSync,
} from 'node:fs'
import { readFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { dirname, join, resolve, sep } from 'node:path'

export interface BackupManifest {
  version: 1
  createdAt: string
  source: string
  backup: string
  sha256: string
}

const require = createRequire(import.meta.url)
const digest = (content: Buffer) => createHash('sha256').update(content).digest('hex')

function decodeManifest(bytes: Buffer): BackupManifest {
  const data: unknown = JSON.parse(bytes.toString('utf8'))
  if (
    !data ||
    typeof data !== 'object' ||
    !('version' in data) ||
    data.version !== 1 ||
    !('source' in data) ||
    typeof data.source !== 'string' ||
    !('backup' in data) ||
    typeof data.backup !== 'string' ||
    !('createdAt' in data) ||
    typeof data.createdAt !== 'string' ||
    !('sha256' in data) ||
    typeof data.sha256 !== 'string' ||
    !/^[a-f0-9]{64}$/u.test(data.sha256)
  )
    throw new Error('unsupported backup manifest')
  return { version: 1, source: data.source, backup: data.backup, createdAt: data.createdAt, sha256: data.sha256 }
}

function optionalRead(path: string): Buffer | undefined {
  try {
    return readFileSync(path)
  } catch (error) {
    if (error instanceof Error && 'code' in error && error.code === 'ENOENT') return undefined
    throw error
  }
}

function syncDirectory(path: string): void {
  if (process.platform === 'win32') return
  const fd = openSync(path, 'r')
  try {
    fsyncSync(fd)
  } finally {
    closeSync(fd)
  }
}

function stage(path: string, content: Buffer | string): void {
  writeFileSync(path, content, { mode: 0o600, flush: true })
}

function publish(from: string, to: string): void {
  renameSync(from, to)
  syncDirectory(dirname(to))
}

const encode = (manifest: BackupManifest) => JSON.stringify(manifest, null, 2) + '\n'

/** Keep the old v1 manifest usable while replacing its raw payload. */
function preservePrevious(manifestFile: string, destination: string, work: string): void {
  const bytes = optionalRead(manifestFile)
  if (!bytes) return
  const prior = decodeManifest(bytes)
  if (resolve(prior.backup) !== destination) return
  const content = optionalRead(destination)
  if (!content || digest(content) !== prior.sha256) return
  const saved = join(work, 'previous')
  stage(saved, content)
  syncDirectory(work)
  const redirect = join(work, 'redirect')
  stage(redirect, encode({ ...prior, backup: saved }))
  publish(redirect, manifestFile)
}

/** Create a raw backup and a v1 sidecar, with one OS-released lease per destination. */
export async function createBackup(source: string, destination = `${source}.bak`): Promise<BackupManifest> {
  source = resolve(source)
  destination = resolve(destination)
  const manifestFile = destination + '.manifest.json'
  const work = manifestFile + '.work'
  if (
    source === destination ||
    source === manifestFile ||
    source.startsWith(work + sep) ||
    destination === source + '.previous'
  ) {
    throw new Error('backup overlaps the source or its rolling copy')
  }
  const content = await readFile(source)
  const manifest: BackupManifest = {
    version: 1,
    createdAt: new Date().toISOString(),
    source,
    backup: destination,
    sha256: digest(content),
  }
  mkdirSync(work, { recursive: true, mode: 0o700 })
  const info = lstatSync(work)
  if (
    !info.isDirectory() ||
    (process.platform !== 'win32' && ((info.mode & 0o077) !== 0 || info.uid !== process.getuid?.()))
  ) {
    throw new Error('private backup workspace required')
  }
  const { DatabaseSync } = require('node:sqlite') as typeof import('node:sqlite')
  const lease = new DatabaseSync(join(work, 'lease'))
  try {
    lease.exec('PRAGMA busy_timeout = 5000; BEGIN IMMEDIATE')
    const payload = join(work, 'payload')
    const next = join(work, 'manifest')
    stage(payload, content)
    stage(next, encode(manifest))
    preservePrevious(manifestFile, destination, work)
    publish(payload, destination)
    publish(next, manifestFile)
    rmSync(join(work, 'previous'), { force: true })
    return manifest
  } finally {
    lease.close()
  }
}

/** Restore the checksum-verified generation selected by the supplied v1 sidecar. */
export async function restoreBackup(manifestFile: string): Promise<BackupManifest> {
  let bytes = await readFile(manifestFile)
  for (let attempt = 0; attempt < 4; attempt++) {
    const manifest = decodeManifest(bytes)
    const content = optionalRead(manifest.backup)
    if (content && digest(content) === manifest.sha256) {
      const temp = join(dirname(manifest.source), `.bybit-restore-${randomUUID()}`)
      try {
        stage(temp, content)
        publish(temp, manifest.source)
      } finally {
        rmSync(temp, { force: true })
      }
      return manifest
    }
    // A concurrent writer can move the previously selected payload between the two reads.
    const latest = await readFile(manifestFile)
    if (latest.equals(bytes)) throw new Error('backup checksum mismatch; refusing restore')
    bytes = latest
  }
  throw new Error('backup changed during restore; retry')
}
