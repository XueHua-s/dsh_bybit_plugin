/** Resolve environment-owned defaults without moving or overwriting legacy user files. */
import { closeSync, constants, fstatSync, lstatSync, openSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { readBybitPrivateObject } from './bybit-private-json.js'
import { readSecretObject } from './credential-vault.js'
import { ProtectedSecretError, protectedDocument } from './credential-envelope.js'

export type StorageEnvironment = 'live' | 'demo' | 'testnet'
export type CredentialsDocument = { apiKey: string; apiSecret: string; env?: string }
const EMPTY = { apiKey: '', apiSecret: '' }
const STATE_LIMIT = 16 * 1024 * 1024

function text(value: unknown): string {
  return typeof value === 'string' ? value.trim() : ''
}
function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}
function environment(value: unknown): StorageEnvironment | undefined {
  return value === 'mainnet' ? 'live' : value === 'demo' || value === 'testnet' || value === 'live' ? value : undefined
}
function present(file: string): boolean {
  try {
    lstatSync(file)
    return true
  } catch (error) {
    if (typeof error === 'object' && error !== null && 'code' in error && error.code === 'ENOENT') return false
    // oxlint-disable-next-line eslint/preserve-caught-error -- private filesystem diagnostics must stay private.
    throw new Error('Could not inspect configured environment storage')
  }
}

export class StateEnvironmentConflict extends Error {
  constructor() {
    super('The configured state file belongs to a different environment')
  }
}

/** Only explicit state-owned markers count; arbitrary unknown fields and notes never do. */
export function stateEnvironment(value: unknown): StorageEnvironment | undefined {
  if (!record(value)) return undefined
  const markers = [value.env, value.environment]
  if (
    markers.some(
      (marker) => marker !== undefined && marker !== null && marker !== '' && environment(marker) === undefined,
    )
  )
    throw new StateEnvironmentConflict()
  const short = environment(value.env)
  const long = environment(value.environment)
  if (short !== undefined && long !== undefined && short !== long) throw new StateEnvironmentConflict()
  return short ?? long
}

export function assertStateEnvironment(value: unknown, expected: StorageEnvironment, required = false): void {
  const actual = stateEnvironment(value)
  if ((actual !== undefined && actual !== expected) || (required && actual !== expected))
    throw new StateEnvironmentConflict()
}

/** A bounded, same-owner, non-symlink source is read once; never repair this legacy file. */
function legacyStateDocument(file: string): Record<string, unknown> | undefined {
  if (!present(file)) return undefined
  const fd = openSync(file, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  let value: unknown
  try {
    const info = fstatSync(fd)
    if (
      !info.isFile() ||
      info.size > STATE_LIMIT ||
      (info.mode & 0o022) !== 0 ||
      (typeof process.getuid === 'function' && info.uid !== process.getuid())
    )
      throw new Error('Legacy state source is not an operator-controlled regular file')
    value = JSON.parse(readFileSync(fd, 'utf8'))
  } finally {
    closeSync(fd)
  }
  if (!record(value) || value.version !== 1 || !record(value.paper)) throw new Error('unexpected legacy state shape')
  return value
}

export function readLegacyState(file: string, expected: StorageEnvironment): Record<string, unknown> | undefined {
  const value = legacyStateDocument(file)
  if (value !== undefined) assertStateEnvironment(value, expected, true)
  return value
}

function probeSources(root: string, env: StorageEnvironment) {
  let legacyCredentials: Record<string, unknown> | undefined
  let stateEnv: StorageEnvironment | undefined
  if (env !== 'live') {
    try {
      legacyCredentials = readBybitPrivateObject(join(root, 'credentials.json'))
    } catch {
      /* Unselected source. */
    }
    try {
      stateEnv = stateEnvironment(legacyStateDocument(join(root, 'state.json')))
    } catch {
      /* Not an owned source. */
    }
  }
  return { legacyCredentials, stateEnv }
}

function selectDirectory(root: string, env: StorageEnvironment, sources: ReturnType<typeof probeSources>): string {
  if (env === 'demo' || env === 'live') return join(root, env)
  const isolated = join(root, 'testnet')
  const credentialEnv = environment(sources.legacyCredentials?.env ?? sources.legacyCredentials?.environment)
  return (credentialEnv !== undefined && credentialEnv !== env) ||
    (sources.stateEnv !== undefined && sources.stateEnv !== env) ||
    present(join(isolated, 'credentials.json')) ||
    present(join(isolated, 'state.json'))
    ? isolated
    : root
}

/** Shared defaults for Host, file credential management and the legacy OAuth CLI. */
export function environmentDirectory(root: string, env: StorageEnvironment): string {
  return selectDirectory(root, env, probeSources(root, env))
}

function decodeCredentials(values: Record<string, unknown> | undefined, expectedEnv?: string): CredentialsDocument {
  if (values === undefined) return { ...EMPTY }
  const rawKey = values.apiKey ?? values.key
  const rawSecret = values.apiSecret ?? values.secret
  if (
    (rawKey !== undefined && typeof rawKey !== 'string') ||
    (rawSecret !== undefined && typeof rawSecret !== 'string')
  )
    throw new Error('The configured Bybit credentials file must contain string key fields')
  const apiKey = text(rawKey)
  const apiSecret = text(rawSecret)
  if ((apiKey === '') !== (apiSecret === ''))
    throw new Error('The configured Bybit credentials file must contain a complete key pair')
  if (
    values.env !== undefined &&
    (typeof values.env !== 'string' || (expectedEnv !== undefined && values.env !== expectedEnv))
  )
    throw new Error('The configured Bybit credentials file belongs to a different environment')
  if (expectedEnv === 'live' && apiKey !== '' && values.env !== 'live')
    throw new Error('Mainnet credentials must include an explicit live environment marker')
  return { apiKey, apiSecret, ...(typeof values.env === 'string' ? { env: values.env } : {}) }
}

export function readCredentialsFile(file: string, expectedEnv?: string): CredentialsDocument {
  if (expectedEnv !== 'demo' && expectedEnv !== 'testnet' && expectedEnv !== 'live') {
    const raw = readBybitPrivateObject(file)
    if (raw !== undefined && protectedDocument(raw)) throw new ProtectedSecretError()
    return decodeCredentials(raw, expectedEnv)
  }
  return decodeCredentials(
    readSecretObject(file, { purpose: 'bybit-credentials', environment: expectedEnv }),
    expectedEnv,
  )
}

export function environmentStorage(config: Record<string, unknown>, env: StorageEnvironment, root: string) {
  const rootCredentials = join(root, 'credentials.json')
  const rootState = join(root, 'state.json')
  const sources = probeSources(root, env)
  const { legacyCredentials, stateEnv } = sources
  const directory = selectDirectory(root, env, sources)
  const explicitCredentials = text(config.credentialsFile)
  const explicitState = text(config.stateFile)
  const credentialsFile = explicitCredentials || join(directory, 'credentials.json')
  const stateFile = explicitState || join(directory, 'state.json')
  const primaryPresent = present(credentialsFile)
  let credentials: CredentialsDocument = { ...EMPTY }
  let credentialReadError: string | undefined
  try {
    credentials = readCredentialsFile(credentialsFile, env)
  } catch (error) {
    if (error instanceof ProtectedSecretError) credentialReadError = error.message
    else throw error
  }
  let credentialSource = credentials.apiKey === '' ? 'none' : 'legacy credentials file'
  if (
    env !== 'live' &&
    credentialsFile !== rootCredentials &&
    explicitCredentials === '' &&
    !primaryPresent &&
    (legacyCredentials?.env ?? legacyCredentials?.environment) === env
  ) {
    try {
      credentials = readCredentialsFile(rootCredentials, env)
      credentialSource =
        credentials.apiKey === ''
          ? 'none'
          : `legacy ${env === 'demo' ? 'Demo' : 'Testnet'} credentials file (read-only)`
    } catch (error) {
      if (error instanceof ProtectedSecretError) credentialReadError = error.message
      /* Invalid optional legacy input is never a substitute for a valid new source. */
    }
  }
  const legacyStateFile =
    explicitState === '' && stateFile !== rootState && !present(stateFile) && stateEnv === env ? rootState : undefined
  if (credentialReadError) credentialSource = 'protected credentials unavailable'
  return {
    credentialsFile,
    stateFile,
    credentials,
    credentialSource,
    credentialReadError,
    ...(legacyStateFile ? { legacyStateFile } : {}),
  }
}
