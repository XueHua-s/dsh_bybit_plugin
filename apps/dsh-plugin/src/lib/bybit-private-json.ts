/* oxlint-disable eslint/preserve-caught-error -- Private filesystem errors must not expose record data or paths. */
import { closeSync, constants, fstatSync, fsyncSync, openSync, readSync } from 'node:fs'
import { lstat, mkdtemp, rename, rm, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { parseSecretJson } from './credential-envelope.js'
import { privateDirectory } from './credential-key-store.js'

const PRIVATE_LIMIT = 32 * 1024

function missing(error: unknown): boolean {
  return typeof error === 'object' && error !== null && 'code' in error && error.code === 'ENOENT'
}

/** Legacy-only bridge. Node parser and filesystem errors can contain credential bytes or names. */
export type PrivateSnapshot = { bytes: Buffer; identity: string }
export function readBybitPrivateSnapshot(path: string): PrivateSnapshot | undefined {
  let fd: number
  try {
    fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  } catch (error) {
    if (missing(error)) return undefined
    throw new Error('Could not safely read the configured Bybit private file')
  }
  let buffer: Buffer
  let size = 0
  let identity = ''
  try {
    privateDirectory(dirname(path))
    const file = fstatSync(fd)
    const fingerprint = () => {
      const s = fstatSync(fd, { bigint: true })
      return `${s.dev}:${s.ino}:${s.mtimeNs}:${s.ctimeNs}:${s.size}`
    }
    identity = fingerprint()
    if (
      !file.isFile() ||
      file.size > PRIVATE_LIMIT ||
      (typeof process.getuid === 'function' && (file.uid !== process.getuid() || (file.mode & 0o077) !== 0))
    ) {
      throw new Error('Bybit private file must be a bounded owner-only regular file')
    }
    buffer = Buffer.alloc(PRIVATE_LIMIT + 1)
    while (size < buffer.length) {
      const count = readSync(fd, buffer, size, buffer.length - size, null)
      if (count === 0) break
      size += count
    }
    if (size > PRIVATE_LIMIT) throw new Error('Bybit private file is too large')
    if (fingerprint() !== identity) throw new Error('Bybit private file changed')
  } catch {
    throw new Error('Could not safely read the configured Bybit private file')
  } finally {
    closeSync(fd)
  }
  return { bytes: buffer.subarray(0, size), identity }
}

export function readBybitPrivateBytes(path: string): Buffer | undefined {
  return readBybitPrivateSnapshot(path)?.bytes
}

export function readBybitPrivateObject(path: string): Record<string, unknown> | undefined {
  const buffer = readBybitPrivateBytes(path)
  if (buffer === undefined) return undefined
  try {
    return parseSecretJson(buffer)
  } catch {
    throw new Error('The configured Bybit private file contains invalid JSON')
  } finally {
    buffer.fill(0)
  }
}

export async function ensureBybitPrivateDirectory(path: string): Promise<void> {
  try {
    privateDirectory(path, true)
    const directory = await lstat(path)
    if (
      !directory.isDirectory() ||
      (typeof process.getuid === 'function' && (directory.uid !== process.getuid() || (directory.mode & 0o022) !== 0))
    ) {
      throw new Error('Bybit private directory is not operator-controlled')
    }
  } catch {
    throw new Error('Bybit private directory is not operator-controlled')
  }
}

export async function writeBybitPrivateObject(
  path: string,
  value: Record<string, unknown>,
  expected?: PrivateSnapshot | null,
): Promise<void> {
  const parent = dirname(path)
  let scratch: string | undefined
  try {
    if (value.format !== 'bybit-quant-secret-v1' || Object.keys(value).length !== 8)
      throw new Error('Protected publication requires a complete ciphertext envelope')
    await ensureBybitPrivateDirectory(parent)
    const serialized = `${JSON.stringify(value, null, 2)}\n`
    if (Buffer.byteLength(serialized) > PRIVATE_LIMIT) throw new Error('Bybit private file is too large')
    scratch = await mkdtemp(join(parent, '.bybit-write-'))
    const writable = join(scratch, 'record')
    await writeFile(writable, serialized, { flag: 'wx', mode: 0o600 })
    const fd = openSync(writable, constants.O_WRONLY | constants.O_NOFOLLOW)
    try {
      fsyncSync(fd)
    } finally {
      closeSync(fd)
    }
    if (expected !== undefined) {
      const current = readBybitPrivateSnapshot(path)
      if (
        expected === null
          ? current !== undefined
          : current === undefined || current.identity !== expected.identity || !current.bytes.equals(expected.bytes)
      )
        throw new Error('Credential source changed; original retained')
    }
    await rename(writable, path)
    const directory = openSync(parent, constants.O_RDONLY | constants.O_DIRECTORY | constants.O_NOFOLLOW)
    try {
      fsyncSync(directory)
    } finally {
      closeSync(directory)
    }
  } catch {
    throw new Error('Could not safely write the Bybit private file')
  } finally {
    if (scratch !== undefined) await rm(scratch, { recursive: true, force: true }).catch(() => undefined)
  }
}
