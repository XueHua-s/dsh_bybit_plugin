import { createHash, randomUUID } from 'node:crypto'
import {
  closeSync,
  constants,
  fstatSync,
  linkSync,
  mkdirSync,
  openSync,
  readSync,
  renameSync,
  rmSync,
  statSync,
  unlinkSync,
  writeFileSync,
} from 'node:fs'
import { opendir } from 'node:fs/promises'
import { join } from 'node:path'
import { RESEARCH_ID, record } from './research-team-contract.js'

const RECORD_LIMIT = 192_000
const TERMINAL_SUFFIX = '.terminal.json'
type Phase = 'started' | 'terminal' | 'follow-up' | 'provisional' | 'challenge-observation'

export function createResearchStore(directory: string) {
  const latestFile = join(directory, 'latest.json')

  function path(id: string, event: Phase): string {
    if (!RESEARCH_ID.test(id)) throw new Error('invalid_research_id')
    return join(directory, `${id}.${event}.json`)
  }

  function append(id: string, event: Phase, value: Record<string, unknown>): void {
    const target = path(id, event)
    const document = JSON.stringify(value)
    const sha256 = createHash('sha256').update(document).digest('hex')
    const bytes = Buffer.from(JSON.stringify({ document, sha256 }))
    if (bytes.length > RECORD_LIMIT) throw new Error('research_record_too_large')
    mkdirSync(directory, { recursive: true, mode: 0o700 })
    const staged = join(directory, `.${randomUUID()}.pending`)
    writeFileSync(staged, bytes, { flag: 'wx', mode: 0o600 })
    try {
      linkSync(staged, target)
    } finally {
      unlinkSync(staged)
    }
  }

  function read(id: string, event: Phase): Record<string, unknown> | undefined {
    const data = readBounded(path(id, event), RECORD_LIMIT)
    if (data === undefined) return undefined
    const envelope = record(data)
    if (
      typeof envelope.document !== 'string' ||
      createHash('sha256').update(envelope.document).digest('hex') !== envelope.sha256
    ) {
      throw new Error('research_record_unavailable')
    }
    const value = record(JSON.parse(envelope.document))
    if (value.jobId !== id) throw new Error('research_record_unavailable')
    return { ...value, record_sha256: envelope.sha256 }
  }

  function remember(id: string): void {
    const staged = join(directory, `.${randomUUID()}.pending`)
    try {
      writeFileSync(staged, JSON.stringify(id), { flag: 'wx', mode: 0o600 })
      renameSync(staged, latestFile)
    } finally {
      rmSync(staged, { force: true })
    }
  }

  function latest(): string | undefined {
    const id = readBounded(latestFile, 64)
    if (id === undefined) return undefined
    if (typeof id !== 'string' || !RESEARCH_ID.test(id)) throw new Error('research_record_unavailable')
    return id
  }

  function stamp(): bigint | undefined {
    return statSync(directory, { throwIfNoEntry: false, bigint: true })?.mtimeNs
  }

  async function* terminalIds(signal: AbortSignal): AsyncIterable<string> {
    let entries: Awaited<ReturnType<typeof opendir>>
    try {
      entries = await opendir(directory)
    } catch (error: unknown) {
      if (error instanceof Error && 'code' in error && error.code === 'ENOENT') return
      throw error
    }
    for await (const file of entries) {
      if (signal.aborted) return
      if (!file.isFile() || !file.name.endsWith(TERMINAL_SUFFIX)) continue
      const id = file.name.slice(0, -TERMINAL_SUFFIX.length)
      if (RESEARCH_ID.test(id)) yield id
    }
  }

  return { append, read, remember, latest, stamp, terminalIds }
}

function readBounded(file: string, limit: number): unknown {
  let descriptor: number
  try {
    descriptor = openSync(file, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  } catch (error: unknown) {
    if (error instanceof Error && 'code' in error && error.code === 'ENOENT') return undefined
    throw error
  }
  try {
    if (!fstatSync(descriptor).isFile()) throw new Error('research_record_unavailable')
    const buffer = Buffer.alloc(limit + 1)
    let length = 0
    while (length < buffer.length) {
      const count = readSync(descriptor, buffer, length, buffer.length - length, null)
      if (count === 0) break
      length += count
    }
    if (length === 0 || length > limit) throw new Error('research_record_unavailable')
    return JSON.parse(buffer.subarray(0, length).toString('utf8')) as unknown
  } finally {
    closeSync(descriptor)
  }
}
