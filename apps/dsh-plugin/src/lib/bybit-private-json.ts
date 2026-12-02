import { closeSync, constants, fstatSync, openSync, readSync } from 'node:fs'
import { lstat, mkdir, mkdtemp, rename, rm, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'

const PRIVATE_LIMIT = 16 * 1024

function missing(error: unknown): boolean {
  return typeof error === 'object' && error !== null && 'code' in error && error.code === 'ENOENT'
}

/** Legacy-only bridge. Node parser and filesystem errors can contain credential bytes or names. */
export function readBybitPrivateObject(path: string): Record<string, unknown> | undefined {
  let fd: number
  try {
    fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  } catch (error) {
    if (missing(error)) return undefined
    throw new Error('Could not safely read the configured Bybit private file')
  }
  let buffer: Buffer
  let size = 0
  try {
    const file = fstatSync(fd)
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
  } catch {
    throw new Error('Could not safely read the configured Bybit private file')
  } finally {
    closeSync(fd)
  }
  let value: unknown
  try {
    value = JSON.parse(new TextDecoder('utf8', { fatal: true }).decode(buffer.subarray(0, size)))
  } catch {
    throw new Error('The configured Bybit private file contains invalid JSON')
  } finally {
    buffer.fill(0)
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    throw new Error('The configured Bybit private file must contain a JSON object')
  }
  return value as Record<string, unknown>
}

export async function ensureBybitPrivateDirectory(path: string): Promise<void> {
  try {
    await mkdir(path, { recursive: true, mode: 0o700 })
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

export async function writeBybitPrivateObject(path: string, value: unknown): Promise<void> {
  const parent = dirname(path)
  let scratch: string | undefined
  try {
    await ensureBybitPrivateDirectory(parent)
    const serialized = `${JSON.stringify(value, null, 2)}\n`
    if (Buffer.byteLength(serialized) > PRIVATE_LIMIT) throw new Error('Bybit private file is too large')
    scratch = await mkdtemp(join(parent, '.bybit-write-'))
    const writable = join(scratch, 'record')
    await writeFile(writable, serialized, { flag: 'wx', mode: 0o600 })
    await rename(writable, path)
  } catch {
    throw new Error('Could not safely write the Bybit private file')
  } finally {
    if (scratch !== undefined) await rm(scratch, { recursive: true, force: true }).catch(() => undefined)
  }
}
