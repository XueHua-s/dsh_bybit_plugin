#!/usr/bin/env node
/**
 * Write Bybit API credentials without putting them in a chat, a shell history,
 * or the profile patch.
 *
 * Copy the value in the Bybit console, then run:
 *
 *   pnpm run credentials -- key        # reads the clipboard into apiKey
 *   pnpm run credentials -- secret     # reads the clipboard into apiSecret
 *   pnpm run credentials -- status     # shows which fields are configured
 *   pnpm run credentials -- clear      # removes both values
 *   pnpm run credentials -- key --stdin
 *
 * The file is created with mode 600 under $DSH_HOME/bybit-quant/credentials.json,
 * the same path the plugin reads when the profile config has no apiKey/apiSecret.
 */
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { environmentDirectory } from '../src/lib/environment-storage.ts'
import { protectSecretObject, readSecretObject, updateSecretObject } from '../src/lib/credential-vault.ts'
import { bybitSecret } from '../src/lib/bybit-oauth-protocol.ts'

const home =
  process.env.DSH_HOME !== undefined && process.env.DSH_HOME !== '' ? process.env.DSH_HOME : join(homedir(), '.dsh')
const raw = process.argv.slice(2).filter((value) => value !== '--')
const envArg = raw.find((value) => value.startsWith('--env='))?.slice('--env='.length) ?? 'testnet'
if (envArg !== 'testnet' && envArg !== 'demo' && envArg !== 'live')
  throw new Error('--env must be testnet, demo or live')
const root = join(home, 'bybit-quant')
const file = join(environmentDirectory(root, envArg), 'credentials.json')
const argumentsList = raw.filter((value) => !value.startsWith('--env='))
const field = argumentsList[0] ?? 'status'
const useStdin = argumentsList.includes('--stdin')
const scope = { purpose: 'bybit-credentials', environment: envArg } as const

/** Clipboard on macOS, or stdin for other platforms and scripts. */
function readValue() {
  if (useStdin) {
    return readFileSync(0, 'utf8').trim()
  }
  try {
    return execFileSync('/usr/bin/pbpaste', { encoding: 'utf8' }).trim()
  } catch {
    console.error('cannot read the clipboard here; copy the value and rerun with --stdin < value')
    process.exit(1)
  }
}

function presence(value: unknown): string {
  return typeof value === 'string' && value !== '' ? 'set' : '(empty)'
}

if (argumentsList.length > 1 && !(argumentsList.length === 2 && (field === 'key' || field === 'secret') && useStdin)) {
  console.error('Usage: credentials [--env=testnet|demo|live] key|secret [--stdin] | status | clear | protect')
  process.exit(1)
}

const primary = readSecretObject(file, scope)
let legacy: Record<string, unknown> | undefined
if (!existsSync(file) && file !== join(root, 'credentials.json') && envArg !== 'live') {
  try {
    legacy = readSecretObject(join(root, 'credentials.json'), scope)
  } catch {
    /* An unselected old source is optional. */
  }
}
const document = primary ?? (legacy?.env === envArg ? legacy : {})
if (document.env !== undefined && document.env !== envArg) {
  throw new Error('Refusing to access a Bybit credentials file for a different environment')
}
if (field === 'status') {
  console.log(`file     ${file}`)
  console.log(`apiKey   ${presence(document.apiKey ?? document.key)}`)
  console.log(`apiSecret ${presence(document.apiSecret ?? document.secret)}`)
  const environment = document.env
  console.log(
    `env      ${environment === 'testnet' || environment === 'demo' || environment === 'live' ? environment : '(unspecified)'}`,
  )
  process.exit(0)
}

if (field === 'clear') {
  await updateSecretObject(file, scope, () => ({ env: envArg }))
  console.log('credentials cleared')
  process.exit(0)
}

if (field === 'protect') {
  const migrationFile = primary === undefined && legacy?.env === envArg ? join(root, 'credentials.json') : file
  await protectSecretObject(migrationFile, scope, (existing) => {
    if (
      !bybitSecret(existing.apiKey ?? existing.key) ||
      !bybitSecret(existing.apiSecret ?? existing.secret) ||
      (existing.env !== undefined && existing.env !== envArg) ||
      (envArg === 'live' && existing.env !== 'live')
    )
      throw new Error('Protect requires a valid existing environment-owned key pair')
  })
  console.log('credentials protected; older programs cannot read this format')
  process.exit(0)
}

if (field !== 'key' && field !== 'secret') {
  console.error('usage: pnpm run credentials -- key|secret|status|clear [--stdin]')
  process.exit(1)
}

const value = readValue()
if (value === '') {
  console.error('the value is empty; nothing written')
  process.exit(1)
}
if (/\s/.test(value)) {
  console.error('the value contains whitespace; copy only the key or secret itself')
  process.exit(1)
}

document.env = envArg
if (field === 'key') document.apiKey = value
else document.apiSecret = value

await updateSecretObject(file, scope, (current) => {
  const next = current ?? document
  if (next.env !== undefined && next.env !== envArg)
    throw new Error('Refusing to replace a Bybit credentials file for a different environment')
  return { ...next, env: envArg, [field === 'key' ? 'apiKey' : 'apiSecret']: value }
})
console.log(`${field} written to ${file}`)
