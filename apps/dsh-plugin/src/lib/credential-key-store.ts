/* oxlint-disable eslint/preserve-caught-error -- Private filesystem errors must not expose record data or paths. */
/** Master keys never enter record files, command arguments or diagnostics. */
import { spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { constants, closeSync, fstatSync, lstatSync, mkdirSync, openSync, readSync, realpathSync } from 'node:fs'
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'

export const VAULT_KEY_ENV = 'BYBIT_QUANT_VAULT_KEY_FILE'
export const VAULT_SERVICE = 'bybit-quant.local-vault'
export const VAULT_ACCOUNT = 'local-master-v1'
const ERROR = 'Secure credential key unavailable'

export function privateDirectory(path: string, create = false): string {
  const absolute = resolve(path)
  let current: string = sep
  for (const part of absolute.split(sep).filter(Boolean)) {
    current = resolve(current, part)
    try {
      lstatSync(current)
    } catch (error) {
      if (!create || !(typeof error === 'object' && error !== null && 'code' in error && error.code === 'ENOENT'))
        throw new Error(ERROR)
      try {
        mkdirSync(current, { mode: 0o700 })
      } catch (creation) {
        if (!(typeof creation === 'object' && creation !== null && 'code' in creation && creation.code === 'EEXIST'))
          throw new Error(ERROR)
      }
    }
    let info = lstatSync(current)
    // macOS provides these root-owned system aliases. No user-controlled symlink is followed.
    if (
      process.platform === 'darwin' &&
      ['/var', '/tmp'].includes(current) &&
      info.uid === 0 &&
      info.isSymbolicLink() &&
      realpathSync(current) === `/private${current}`
    ) {
      current = `/private${current}`
      info = lstatSync(current)
    }
    const stickyRoot = info.uid === 0 && (info.mode & 0o1000) !== 0
    if (
      !info.isDirectory() ||
      (typeof process.getuid === 'function' && ![0, process.getuid()].includes(info.uid)) ||
      ((info.mode & 0o022) !== 0 && !stickyRoot)
    )
      throw new Error(ERROR)
  }
  return current
}

/** Resolve safe existing ancestors, preserving a not-yet-created suffix without following user links. */
function physicalStoragePath(path: string): string {
  const suffix = [basename(path)]
  let parent = dirname(resolve(path))
  while (true) {
    try {
      lstatSync(parent)
      break
    } catch (error) {
      if (!(typeof error === 'object' && error !== null && 'code' in error && error.code === 'ENOENT'))
        throw new Error(ERROR)
      suffix.unshift(basename(parent))
      const next = dirname(parent)
      if (next === parent) throw new Error(ERROR)
      parent = next
    }
  }
  return join(privateDirectory(parent), ...suffix)
}

export function decodeMasterKey(value: Buffer): Buffer {
  const encoded = value.toString('ascii').replace(/\n$/u, '')
  const key = Buffer.from(encoded, 'base64')
  if (
    key.length !== 32 ||
    key.toString('base64') !== encoded ||
    !value.equals(Buffer.from(`${encoded}${value.at(-1) === 10 ? '\n' : ''}`, 'ascii'))
  )
    throw new Error(ERROR)
  return key
}

function systemCommand(args: string[], input?: string): Buffer | undefined {
  const env: NodeJS.ProcessEnv = { PATH: '/usr/bin:/bin', LANG: 'C' }
  for (const name of ['HOME', 'USER', 'LOGNAME']) if (process.env[name] !== undefined) env[name] = process.env[name]
  const result = spawnSync('/usr/bin/security', args, {
    input,
    env,
    timeout: 10_000,
    maxBuffer: 4096,
    encoding: 'buffer',
  })
  if (result.error || result.status !== 0) return undefined
  return result.stdout
}

/** Explicit mounts take precedence. A decrypt can never initialize or rotate a key. */
export function masterKey(storagePath: string, create: boolean): Buffer {
  try {
    const configured = process.env[VAULT_KEY_ENV]
    if (configured !== undefined) {
      if (!configured || !isAbsolute(configured) || configured.split(sep).includes('..')) throw new Error(ERROR)
      const path = physicalStoragePath(configured)
      const parent = dirname(physicalStoragePath(storagePath))
      const difference = relative(parent, path)
      if (difference === '' || (!difference.startsWith(`..${sep}`) && difference !== '..' && !isAbsolute(difference)))
        throw new Error(ERROR)
      privateDirectory(dirname(path))
      const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
      try {
        const info = fstatSync(fd)
        if (
          !info.isFile() ||
          info.size > 45 ||
          (info.mode & 0o077) !== 0 ||
          (typeof process.getuid === 'function' && info.uid !== process.getuid())
        )
          throw new Error(ERROR)
        const value = Buffer.alloc(46)
        const length = readSync(fd, value, 0, value.length, 0)
        try {
          if (length > 45 || fstatSync(fd).size !== info.size) throw new Error(ERROR)
          return decodeMasterKey(value.subarray(0, length))
        } finally {
          value.fill(0)
        }
      } finally {
        closeSync(fd)
      }
    }
    if (process.platform !== 'darwin') throw new Error(ERROR)
    const lookup = () => systemCommand(['find-generic-password', '-s', VAULT_SERVICE, '-a', VAULT_ACCOUNT, '-w'])
    const existing = lookup()
    if (existing !== undefined) return decodeMasterKey(existing)
    if (!create) throw new Error(ERROR)
    // Atomic Keychain add without -U never replaces an existing or locked item.
    // A concurrent creator wins through readback; the candidate only travels on stdin.
    systemCommand(
      ['-i'],
      `add-generic-password -s ${VAULT_SERVICE} -a ${VAULT_ACCOUNT} -w ${randomBytes(32).toString('base64')}\n`,
    )
    const winner = lookup()
    if (winner === undefined) throw new Error(ERROR)
    return decodeMasterKey(winner)
  } catch {
    throw new Error(ERROR)
  }
}
