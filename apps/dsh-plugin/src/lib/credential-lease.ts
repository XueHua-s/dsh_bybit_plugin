/* oxlint-disable eslint/preserve-caught-error -- Private filesystem errors must not expose record data or paths. */
/** Secret-free SQLite write lease: the OS releases it after normal exit or a killed writer. */
import { constants, closeSync, fstatSync, lstatSync, mkdirSync, openSync } from 'node:fs'
import { createRequire } from 'node:module'
import { basename, dirname, join } from 'node:path'
import { privateDirectory } from './credential-key-store.js'

const require = createRequire(import.meta.url)
const queues = new Map<string, Promise<void>>()
const noop = () => {}

export async function credentialLease(path: string): Promise<() => void> {
  const parent = privateDirectory(dirname(path), true)
  const workspace = join(parent, `.${basename(path)}.vault-lease`)
  try {
    mkdirSync(workspace, { mode: 0o700 })
  } catch (error) {
    if (!(typeof error === 'object' && error !== null && 'code' in error && error.code === 'EEXIST'))
      throw new Error('Private credential lease unavailable')
  }
  const info = lstatSync(workspace)
  if (
    !info.isDirectory() ||
    (info.mode & 0o077) !== 0 ||
    (typeof process.getuid === 'function' && info.uid !== process.getuid())
  )
    throw new Error('Private credential lease unavailable')
  const previous = queues.get(workspace) ?? Promise.resolve()
  let releaseQueue: () => void = noop
  const current = new Promise<void>((resolve) => {
    releaseQueue = resolve
  })
  queues.set(workspace, current)
  await previous
  let lease: import('node:sqlite').DatabaseSync | undefined
  try {
    const file = join(workspace, 'lease')
    const fd = openSync(
      file,
      constants.O_WRONLY | constants.O_CREAT | constants.O_NOFOLLOW | constants.O_NONBLOCK,
      0o600,
    )
    try {
      const status = fstatSync(fd)
      if (
        !status.isFile() ||
        (status.mode & 0o077) !== 0 ||
        status.nlink !== 1 ||
        (typeof process.getuid === 'function' && status.uid !== process.getuid())
      )
        throw new Error('Private credential lease unavailable')
    } finally {
      closeSync(fd)
    }
    const { DatabaseSync } = require('node:sqlite') as typeof import('node:sqlite')
    lease = new DatabaseSync(file, { allowExtension: false })
    lease.exec('PRAGMA trusted_schema = OFF; PRAGMA busy_timeout = 5000; BEGIN IMMEDIATE')
    return () => {
      lease?.close()
      releaseQueue()
      if (queues.get(workspace) === current) queues.delete(workspace)
    }
  } catch {
    lease?.close()
    releaseQueue()
    if (queues.get(workspace) === current) queues.delete(workspace)
    throw new Error('Private credential lease unavailable')
  }
}
