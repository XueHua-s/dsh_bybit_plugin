import { randomUUID } from 'node:crypto'
import { createRequire } from 'node:module'
import {
  closeSync,
  fsyncSync,
  mkdirSync,
  openSync,
  readFileSync,
  realpathSync,
  renameSync,
  rmSync,
  writeFileSync,
} from 'node:fs'
import { basename, dirname, join } from 'node:path'
import type { AiLoopDispatch, AiLoopEnvironment, AiLoopLastRun } from './ai-scheduler-contract.js'

export type LoopCheckpoint = {
  nextRunAt: number | null
  lastStartedAt: number | null
  lastRun: AiLoopLastRun | null
  consecutiveFailures: number
  blockedReason: string | null
  cycle: { id: string; pending: readonly AiLoopDispatch[] } | null
}

const empty: LoopCheckpoint = {
  nextRunAt: null,
  lastStartedAt: null,
  lastRun: null,
  consecutiveFailures: 0,
  blockedReason: null,
  cycle: null,
}
const require = createRequire(import.meta.url)

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)
const isTime = (value: unknown): value is number =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
const isId = (value: unknown): value is string => typeof value === 'string' && /^[\w:.-]{1,128}$/u.test(value)

function decode(value: unknown): LoopCheckpoint {
  if (!isObject(value) || value.version !== 1) throw new Error('invalid AI scheduler checkpoint')
  const { nextRunAt, lastStartedAt, lastRun, consecutiveFailures, blockedReason, cycle } = value
  if (
    (nextRunAt !== null && !isTime(nextRunAt)) ||
    (lastStartedAt !== null && !isTime(lastStartedAt)) ||
    !isTime(consecutiveFailures) ||
    consecutiveFailures > 3 ||
    (blockedReason !== null && !isId(blockedReason)) ||
    (lastRun !== null && !validLastRun(lastRun)) ||
    (cycle !== null && !validCycle(cycle))
  ) {
    throw new Error('invalid AI scheduler checkpoint')
  }
  return { nextRunAt, lastStartedAt, lastRun, consecutiveFailures, blockedReason, cycle }
}

function validLastRun(value: unknown): value is AiLoopLastRun {
  return (
    isObject(value) &&
    (value.outcome === 'completed' || value.outcome === 'failed') &&
    isTime(value.decisionsRecorded) &&
    value.decisionsRecorded <= 4 &&
    isTime(value.completedAt) &&
    (value.latestDecisionId === null || isId(value.latestDecisionId)) &&
    [null, 'open', 'flat', 'rejected', 'uncertain', 'queued'].includes(value.latestDecisionStatus as string | null)
  )
}

function validCycle(value: unknown): value is NonNullable<LoopCheckpoint['cycle']> {
  return (
    isObject(value) &&
    isId(value.id) &&
    Array.isArray(value.pending) &&
    value.pending.length <= 4 &&
    value.pending.every(
      (item: unknown) =>
        isObject(item) &&
        (item.kind === 'local' || item.kind === 'paper' || item.kind === 'testnet' || item.kind === 'mainnet') &&
        isId(item.requestId) &&
        (item.kind === 'local' ? item.sessionId === null : isId(item.sessionId)),
    )
  )
}

function codeOf(error: unknown, field: 'code' | 'errcode'): unknown {
  return isObject(error) ? error[field] : undefined
}

/** One local Profile lease and one versioned, independently durable checkpoint. */
export function acquireAiLoopCheckpoint(stateFile: string, environment: AiLoopEnvironment) {
  const directory = dirname(stateFile)
  mkdirSync(directory, { recursive: true, mode: 0o700 })
  const prefix = join(realpathSync(directory), basename(stateFile))
  const file = `${prefix}.ai-loop.${environment}.json`
  const { DatabaseSync } = require('node:sqlite') as typeof import('node:sqlite')
  const lock = new DatabaseSync(`${prefix}.ai-loop.lease`)
  try {
    lock.exec('PRAGMA busy_timeout = 0; BEGIN IMMEDIATE')
  } catch (error) {
    lock.close()
    // SQLITE_BUSY can include an extended result code.
    const sqliteCode = codeOf(error, 'errcode')
    if (typeof sqliteCode === 'number' && (sqliteCode & 0xff) === 5) return undefined
    throw error
  }
  let checkpoint = empty
  try {
    checkpoint = decode(JSON.parse(readFileSync(file, 'utf8')))
  } catch (error) {
    if (codeOf(error, 'code') !== 'ENOENT') {
      lock.close()
      throw error
    }
  }
  return {
    get current() {
      return checkpoint
    },
    save(next: LoopCheckpoint) {
      if (!lock.isOpen) throw new Error('AI scheduler lease is closed')
      const temporary = `${file}.${randomUUID()}.tmp`
      try {
        writeFileSync(temporary, JSON.stringify({ version: 1, ...next }), { mode: 0o600, flag: 'wx', flush: true })
        renameSync(temporary, file)
        if (process.platform !== 'win32') {
          const directoryHandle = openSync(dirname(file), 'r')
          try {
            fsyncSync(directoryHandle)
          } finally {
            closeSync(directoryHandle)
          }
        }
        checkpoint = next
      } finally {
        rmSync(temporary, { force: true })
      }
    },
    close() {
      if (lock.isOpen) lock.close()
    },
  }
}
