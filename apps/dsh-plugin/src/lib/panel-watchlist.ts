import { createHash, randomUUID } from 'node:crypto'
import {
  closeSync,
  constants,
  fstatSync,
  mkdirSync,
  openSync,
  readSync,
  renameSync,
  rmSync,
  writeFileSync,
} from 'node:fs'
import { dirname } from 'node:path'
import { instrumentKey, WATCHLIST_LIMIT, type WatchedInstrument, type Watchlist } from '../instrument-panel-contract.js'
import type { Env } from './bybit-types.js'
import { assetPattern } from './bybit-read-wire.js'

const fileLimit = 4096

/** A display preference document with no overlap with trading or AI state. */
export function panelWatchlist(file: string) {
  const describe = (entries: WatchedInstrument[]): Watchlist => ({
    entries,
    revision: createHash('sha256').update(JSON.stringify(entries)).digest('hex'),
  })

  function read(): Watchlist {
    let fd: number
    try {
      fd = openSync(file, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
    } catch (error: unknown) {
      if (error instanceof Error && 'code' in error && error.code === 'ENOENT') return describe([])
      throw error
    }
    try {
      if (!fstatSync(fd).isFile()) throw new Error('watchlist_file_invalid')
      const bytes = Buffer.alloc(fileLimit + 1)
      let size = 0
      while (size < bytes.length) {
        const count = readSync(fd, bytes, size, bytes.length - size, null)
        if (count === 0) break
        size += count
      }
      if (size > fileLimit) throw new Error('watchlist_file_too_large')
      const document: unknown = JSON.parse(bytes.subarray(0, size).toString('utf8'))
      if (!object(document) || document.version !== 1 || Object.keys(document).length !== 2)
        throw new Error('watchlist_file_invalid')
      return describe(parseEntries(document.entries))
    } finally {
      closeSync(fd)
    }
  }

  return {
    read,
    replace(baseRevision: string, entries: WatchedInstrument[]): Watchlist | null {
      const next = describe(entries)
      const current = read()
      if (next.revision === current.revision) return current
      if (baseRevision !== current.revision) return null
      mkdirSync(dirname(file), { recursive: true, mode: 0o700 })
      const temporary = `${file}.tmp-${randomUUID()}`
      try {
        writeFileSync(temporary, `${JSON.stringify({ version: 1, entries })}\n`, { mode: 0o600, flag: 'wx' })
        renameSync(temporary, file)
      } finally {
        rmSync(temporary, { force: true })
      }
      return next
    },
  }
}

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function parseEntries(value: unknown): WatchedInstrument[] {
  if (!Array.isArray(value) || value.length > WATCHLIST_LIMIT) throw new Error('watchlist_invalid')
  const seen = new Set<string>()
  return value.map((entry: unknown) => {
    if (
      !object(entry) ||
      Object.keys(entry).length !== 2 ||
      (entry.category !== 'spot' && entry.category !== 'linear') ||
      typeof entry.symbol !== 'string' ||
      !assetPattern.test(entry.symbol)
    ) {
      throw new Error('watchlist_invalid')
    }
    const parsed: WatchedInstrument = { category: entry.category, symbol: entry.symbol }
    const key = instrumentKey(parsed)
    if (seen.has(key)) throw new Error('watchlist_duplicate')
    seen.add(key)
    return parsed
  })
}

export function parseWatchlist(value: unknown): Watchlist & { environment: Env } {
  if (
    !object(value) ||
    Object.keys(value).length !== 3 ||
    typeof value.revision !== 'string' ||
    (value.environment !== 'testnet' && value.environment !== 'demo' && value.environment !== 'live') ||
    !/^[a-f0-9]{64}$/u.test(value.revision)
  )
    throw new Error('watchlist_invalid')
  return { environment: value.environment, revision: value.revision, entries: parseEntries(value.entries) }
}
