#!/usr/bin/env node
import { createHash } from 'node:crypto'
import { closeSync, constants, fstatSync, openSync, readSync } from 'node:fs'
import { parseArgs } from 'node:util'
import { runAlgorithmSandbox, SANDBOX_IMAGE, SANDBOX_SOURCE_LIMIT } from '../dist/lib/sandbox.js'

function readSource(path: string): Buffer {
  const file = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK)
  try {
    if (!fstatSync(file).isFile()) throw new Error('invalid candidate source')
    const source = Buffer.alloc(SANDBOX_SOURCE_LIMIT + 1)
    let length = 0
    while (length < source.length) {
      const count = readSync(file, source, length, source.length - length, null)
      if (count === 0) break
      length += count
    }
    if (length === 0 || length > SANDBOX_SOURCE_LIMIT) throw new Error('invalid candidate size')
    return source.subarray(0, length)
  } finally {
    closeSync(file)
  }
}

async function main(): Promise<void> {
  const { positionals, values } = parseArgs({
    allowPositionals: true,
    options: { 'timeout-ms': { type: 'string' }, 'memory-mb': { type: 'string' } },
  })
  const path = positionals[0]
  if (path === undefined || positionals.length !== 1) throw new Error('invalid arguments')
  const bytes = readSource(path)
  const code = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes)
  const result = await runAlgorithmSandbox({
    code,
    ...(values['timeout-ms'] === undefined ? {} : { timeoutMs: Number(values['timeout-ms']) }),
    ...(values['memory-mb'] === undefined ? {} : { memoryMb: Number(values['memory-mb']) }),
  })
  console.log(
    JSON.stringify({
      kind: 'research_sandbox_receipt',
      trust: 'untrusted_research_output',
      source_sha256: createHash('sha256').update(bytes).digest('hex'),
      image: SANDBOX_IMAGE,
      ok: result.ok,
      timed_out: result.timedOut,
      cleanup_confirmed: result.cleanupConfirmed,
      ...(result.ok ? { output: result.output } : {}),
    }),
  )
  if (!result.ok) process.exitCode = 1
}

try {
  await main()
} catch {
  console.error('Usage: run-research-sandbox <UTF-8 candidate file> [--timeout-ms N] [--memory-mb N]')
  process.exitCode = 2
}
