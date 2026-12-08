/** Authenticated scope is supplied by the caller, never inferred from an untrusted envelope. */
import { createCipheriv, createDecipheriv, randomBytes } from 'node:crypto'
import { masterKey } from './credential-key-store.js'

export type SecretEnvironment = 'demo' | 'testnet' | 'live'
export type SecretPurpose =
  | 'bybit-credentials'
  | 'bybit-oauth-token'
  | 'bybit-oauth-init'
  | 'bybit-oauth-callback'
  | 'native-owner'
export type SecretScope = { purpose: SecretPurpose; environment: SecretEnvironment; context?: string }
const FORMAT = 'bybit-quant-secret-v1'
const KEY_ID = 'local-master-v1'
const ERROR = 'Protected credential document invalid or unavailable'
const FIELDS = ['format', 'purpose', 'environment', 'context', 'key_id', 'nonce', 'ciphertext', 'tag']
const RESERVED = ['format', 'nonce', 'ciphertext', 'tag', 'key_id']
const LIMIT = 16_384
export class ProtectedSecretError extends Error {
  constructor() {
    super(ERROR)
  }
}

function header(scope: SecretScope) {
  const context = scope.context ?? ''
  if (
    !['demo', 'testnet', 'live'].includes(scope.environment) ||
    !['bybit-credentials', 'bybit-oauth-token', 'bybit-oauth-init', 'bybit-oauth-callback', 'native-owner'].includes(
      scope.purpose,
    ) ||
    typeof context !== 'string' ||
    context.length > 256 ||
    (scope.purpose === 'native-owner') !== Boolean(context)
  )
    throw new Error(ERROR)
  return { format: FORMAT, purpose: scope.purpose, environment: scope.environment, context, key_id: KEY_ID }
}

function decode(value: unknown, exact?: number): Buffer {
  if (typeof value !== 'string' || value.length > LIMIT * 2) throw new Error(ERROR)
  const bytes = Buffer.from(value, 'base64')
  if (bytes.toString('base64') !== value || (exact !== undefined && bytes.length !== exact)) throw new Error(ERROR)
  return bytes
}

export function protectedDocument(value: Record<string, unknown>): boolean {
  return RESERVED.some((field) => Object.hasOwn(value, field))
}

export function parseSecretJson(payload: Buffer): Record<string, unknown> {
  // JSON.parse alone silently accepts duplicate keys. Detect decoded keys at every object depth.
  const text = new TextDecoder('utf8', { fatal: true }).decode(payload)
  const stack: (Set<string> | null)[] = []
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i]
    if (char === '{' || char === '[') stack.push(char === '{' ? new Set() : null)
    else if (char === '}' || char === ']') stack.pop()
    else if (char === '"') {
      const start = i++
      while (i < text.length && text[i] !== '"') {
        if (text[i] === '\\') i += 1
        i += 1
      }
      let next = i + 1
      while (/\s/u.test(text[next] ?? '') && next < text.length) next += 1
      if (text[next] === ':') {
        const key: unknown = JSON.parse(text.slice(start, i + 1))
        const keys = stack.at(-1)
        if (typeof key !== 'string' || !keys || keys.has(key)) throw new Error(ERROR)
        keys.add(key)
      }
    }
  }
  const value: unknown = JSON.parse(text)
  if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new Error(ERROR)
  return value as Record<string, unknown>
}

export function openSecret(value: Record<string, unknown>, path: string, scope: SecretScope): Record<string, unknown> {
  let key: Buffer | undefined
  let plaintext: Buffer | undefined
  try {
    const expected = header(scope)
    if (!protectedDocument(value)) return value // Legacy reads do not initialize any vault.
    if (
      Object.keys(value).length !== FIELDS.length ||
      FIELDS.some((field) => !Object.hasOwn(value, field)) ||
      Object.entries(expected).some(([field, expectedValue]) => value[field] !== expectedValue)
    )
      throw new Error(ERROR)
    const nonce = decode(value.nonce, 12)
    const ciphertext = decode(value.ciphertext)
    const tag = decode(value.tag, 16)
    if (ciphertext.length > LIMIT) throw new Error(ERROR)
    key = masterKey(path, false)
    const cipher = createDecipheriv('aes-256-gcm', key, nonce)
    cipher.setAAD(Buffer.from(JSON.stringify(Object.values(expected)), 'utf8'))
    cipher.setAuthTag(tag)
    plaintext = Buffer.concat([cipher.update(ciphertext), cipher.final()])
    return parseSecretJson(plaintext)
  } catch {
    throw new ProtectedSecretError()
  } finally {
    key?.fill(0)
    plaintext?.fill(0)
  }
}

export function sealSecret(value: Record<string, unknown>, path: string, scope: SecretScope): Record<string, unknown> {
  let key: Buffer | undefined
  let plaintext: Buffer | undefined
  try {
    const expected = header(scope)
    plaintext = Buffer.from(JSON.stringify(value), 'utf8')
    if (plaintext.length > LIMIT) throw new Error(ERROR)
    key = masterKey(path, true)
    const nonce = randomBytes(12)
    const cipher = createCipheriv('aes-256-gcm', key, nonce)
    cipher.setAAD(Buffer.from(JSON.stringify(Object.values(expected)), 'utf8'))
    const ciphertext = Buffer.concat([cipher.update(plaintext), cipher.final()])
    return {
      ...expected,
      nonce: nonce.toString('base64'),
      ciphertext: ciphertext.toString('base64'),
      tag: cipher.getAuthTag().toString('base64'),
    }
  } catch {
    throw new Error(ERROR)
  } finally {
    key?.fill(0)
    plaintext?.fill(0)
  }
}
