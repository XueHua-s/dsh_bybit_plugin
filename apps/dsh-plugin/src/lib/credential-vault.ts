/** Legacy reads are passive. Every sensitive update encrypts before publishing a temporary file. */
import { isDeepStrictEqual } from 'node:util'
import { unlinkSync } from 'node:fs'
import { openSecret, parseSecretJson, protectedDocument, sealSecret, type SecretScope } from './credential-envelope.js'
import { readBybitPrivateSnapshot, readBybitPrivateObject, writeBybitPrivateObject } from './bybit-private-json.js'
import { credentialLease } from './credential-lease.js'

export function readSecretObject(path: string, scope: SecretScope): Record<string, unknown> | undefined {
  const value = readBybitPrivateObject(path)
  return value === undefined ? undefined : openSecret(value, path, scope)
}

/** A process-released lease fences read/modify/write and explicit opt-in migration. */
export async function updateSecretObject(
  path: string,
  scope: SecretScope,
  update: (current: Record<string, unknown> | undefined) => Record<string, unknown>,
  protectOnly = false,
): Promise<void> {
  const release = await credentialLease(path)
  let before: ReturnType<typeof readBybitPrivateSnapshot>
  try {
    before = readBybitPrivateSnapshot(path)
    const raw = before === undefined ? undefined : parseSecretJson(before.bytes)
    const current = raw === undefined ? undefined : openSecret(raw, path, scope)
    if (current?.env !== undefined && current.env !== scope.environment)
      throw new Error('Refusing to replace a Bybit credentials file for a different environment')
    const next = update(current)
    if (protectOnly && raw !== undefined && protectedDocument(raw)) return // Authentication and validation already ran.
    const sealed = sealSecret(next, path, scope)
    if (!isDeepStrictEqual(openSecret(sealed, path, scope), next))
      throw new Error('Protected credential verification failed')
    await writeBybitPrivateObject(path, sealed, before ?? null)
  } finally {
    before?.bytes.fill(0)
    release()
  }
}

export async function writeSecretObject(
  path: string,
  value: Record<string, unknown>,
  scope: SecretScope,
): Promise<void> {
  await updateSecretObject(path, scope, () => value)
}

export async function protectSecretObject(
  path: string,
  scope: SecretScope,
  validate: (value: Record<string, unknown>) => void,
): Promise<void> {
  await updateSecretObject(
    path,
    scope,
    (value) => {
      if (value === undefined) throw new Error('No existing credential record to protect')
      validate(value)
      return value
    },
    true,
  )
}

export async function removeSecretObject(path: string, scope: SecretScope): Promise<void> {
  const release = await credentialLease(path)
  try {
    const current = readSecretObject(path, scope)
    if (current === undefined) return
    if (current.env !== undefined && current.env !== scope.environment)
      throw new Error('Standalone credential record belongs to a different environment')
    unlinkSync(path)
  } finally {
    release()
  }
}
