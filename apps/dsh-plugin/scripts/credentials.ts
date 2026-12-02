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
import { readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { readBybitPrivateObject, writeBybitPrivateObject } from '../src/lib/bybit-private-json.ts'

const home =
  process.env.DSH_HOME !== undefined && process.env.DSH_HOME !== '' ? process.env.DSH_HOME : join(homedir(), '.dsh')
const file = join(home, 'bybit-quant', 'credentials.json')
const argumentsList = process.argv.slice(2).filter((value) => value !== '--')
const field = argumentsList[0] ?? 'status'
const useStdin = argumentsList.includes('--stdin')

/** Clipboard on macOS, or stdin for other platforms and scripts. */
function readValue() {
  if (useStdin) {
    return readFileSync(0, 'utf8').trim()
  }
  try {
    return execFileSync('pbpaste', { encoding: 'utf8' }).trim()
  } catch {
    console.error('cannot read the clipboard here; copy the value and rerun with --stdin < value')
    process.exit(1)
  }
}

function presence(value: unknown): string {
  return typeof value === 'string' && value !== '' ? 'set' : '(empty)'
}

if (argumentsList.length > 1 && !(argumentsList.length === 2 && (field === 'key' || field === 'secret') && useStdin)) {
  console.error('Usage: credentials key|secret [--stdin] | status | clear')
  process.exit(1)
}

const document = readBybitPrivateObject(file) ?? {}
if (field === 'status') {
  console.log(`file     ${file}`)
  console.log(`apiKey   ${presence(document.apiKey)}`)
  console.log(`apiSecret ${presence(document.apiSecret)}`)
  const environment = document.env
  console.log(
    `env      ${environment === 'testnet' || environment === 'demo' || environment === 'live' ? environment : '(unspecified)'}`,
  )
  process.exit(0)
}

if (field === 'clear') {
  await writeBybitPrivateObject(file, {})
  console.log('credentials cleared')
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

if (field === 'key') document.apiKey = value
else document.apiSecret = value

await writeBybitPrivateObject(file, document)
console.log(`${field} written to ${file}`)
