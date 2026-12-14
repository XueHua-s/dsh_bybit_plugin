import { execFileSync, spawn } from 'node:child_process'
import { existsSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { dirname, join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { createPaperEngine } from '../../dist/lib/engine-paper.js'

const ledgerCheck = `
import json, sqlite3, sys
from pathlib import Path
db = sqlite3.connect(Path(sys.argv[1]).as_uri() + "?mode=ro", uri=True)
request_id, digest, decision_id, command_id = sys.argv[2:6]
header = db.execute("select id from ai_paper_cycle_receipts where request_id=? and payload_digest=? and decision_id=? and environment='internal_paper'", (request_id, digest, decision_id)).fetchone()
events = db.execute("select status, command_id from ai_paper_cycle_events where receipt_id=? order by sequence", header).fetchall() if header else []
command = db.execute("select state, cumulative_filled from execution_commands where id=? and environment='internal_paper'", (command_id,)).fetchone()
def count(table):
    return db.execute("select count(*) from " + table).fetchone()[0]
native = db.execute("select count(*) from paper_native_events where command_id=? and state='filled' and applied=1", (command_id,)).fetchone()[0]
dispatches = db.execute("select count(*) from command_events where command_id=? and event_id='internal:dispatch'", (command_id,)).fetchone()[0]
print(json.dumps({
    "receipts": count("ai_paper_cycle_receipts"), "commands": count("execution_commands"),
    "linked_fill": bool(events and events[-1] == ("filled", command_id) and command and command[0] == "filled" and float(command[1]) > 0 and native == 1 and dispatches == 1),
    "events": [status for status, _ in events]
}))
`

async function availablePort(): Promise<number> {
  const listener = createServer()
  await new Promise<void>((resolve, reject) => {
    listener.once('error', reject)
    listener.listen(0, '127.0.0.1', resolve)
  })
  const address = listener.address()
  await new Promise<void>((resolve, reject) => listener.close((error) => (error ? reject(error) : resolve())))
  if (!address || typeof address === 'string') throw new Error('fixture_port')
  return address.port
}

export async function paperModelService(python: string, signal: AbortSignal) {
  const root = mkdtempSync(join(realpathSync('/tmp'), 'dsh-paper-eval-'))
  const database = join(root, 'paper.sqlite')
  const socket = join(root, 's')
  const session = 'model-paper-fixture'
  const env = { PATH: `${dirname(python)}:/usr/bin:/bin`, LANG: 'C.UTF-8', HOME: root }
  function run(args: string[]) {
    return execFileSync(python, args, {
      cwd: root,
      env,
      encoding: 'utf8',
      timeout: 30_000,
      stdio: ['ignore', 'pipe', 'pipe'],
    })
  }
  let stopProcess: (() => Promise<void>) | undefined
  try {
    writeFileSync(database, '', { flag: 'wx', mode: 0o600 })
    run([
      '-c',
      "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('PRAGMA user_version=0'); c.close()",
      database,
    ])
    run(['-m', 'quant_data.migrations', database])
    const port = await availablePort()
    const origin = `http://127.0.0.1:${port}`
    const config = {
      paperBaseUrl: origin,
      paperSessionId: session,
      paperCapabilitySocket: socket,
      paperControlEnabled: true,
    }
    const child = spawn(
      python,
      [
        '-m',
        'quant_engine.paper_bootstrap',
        '--database',
        database,
        '--session',
        session,
        '--port',
        String(port),
        '--capability-socket',
        socket,
      ],
      { cwd: root, env, stdio: 'ignore' },
    )
    const exited = new Promise<{ code: number | null; signal: NodeJS.Signals | null } | null>((resolve) => {
      child.once('error', () => resolve(null))
      child.once('close', (code, signal) => resolve({ code, signal }))
    })
    stopProcess = async () => {
      if (child.exitCode === null && child.signalCode === null) child.kill('SIGTERM')
      const exit = await Promise.race([exited, delay(14_000, null, { ref: false })])
      if ((exit?.code === 0 || exit?.signal === 'SIGTERM') && !existsSync(socket)) return
      if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL')
      await exited
      throw new Error('fixture_python_shutdown')
    }
    const client = createPaperEngine(config)
    try {
      const deadline = Date.now() + 30_000
      for (;;) {
        const status = await client.status(signal)
        if (status.ok) break
        if (child.exitCode !== null || child.signalCode !== null || Date.now() >= deadline)
          throw new Error('fixture_python_startup')
        await delay(50, undefined, { signal })
      }
      const start = await client.start(signal)
      if (!start.ok && start.code !== 'outcome_uncertain') throw new Error('fixture_native_start')
      const ready = Date.now() + 25_000
      for (;;) {
        const status = await client.status(signal)
        if (status.ok && status.data.state === 'running' && status.data.ready && status.data.native_process_alive) break
        if (child.exitCode !== null || child.signalCode !== null || Date.now() >= ready)
          throw new Error('fixture_native_start')
        await delay(50, undefined, { signal })
      }
    } finally {
      client.close()
    }
    return {
      config,
      origin,
      ledger(receipt: Record<string, unknown>) {
        const fields = ['request_id', 'payload_digest', 'decision_id', 'command_id']
        const values = fields.map((field) => (typeof receipt[field] === 'string' ? (receipt[field] as string) : ''))
        return JSON.parse(run(['-c', ledgerCheck, database, ...values])) as {
          receipts: number
          commands: number
          linked_fill: boolean
          events: string[]
        }
      },
      async close() {
        try {
          await stopProcess?.()
        } finally {
          rmSync(root, { recursive: true, force: true })
        }
      },
    }
  } catch (error) {
    try {
      await stopProcess?.()
    } catch {
      // Preserve the initial startup error.
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
    throw error
  }
}
