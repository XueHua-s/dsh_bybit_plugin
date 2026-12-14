import { randomUUID } from 'node:crypto'
import { once } from 'node:events'
import { chmodSync, mkdtempSync, realpathSync, rmSync } from 'node:fs'
import { createServer, type Server } from 'node:net'
import { join } from 'node:path'
import { symbol } from './background-model-market.ts'

const origin = 'http://127.0.0.1:39083'
const session = 'background-eval-fixture'
const root = '/api/v1/testnet'

export async function nativeFixture() {
  const directory = mkdtempSync(join(realpathSync('/tmp'), 'bq-eval-'))
  const observe = randomUUID()
  const propose = randomUUID()
  const listeners: Server[] = []
  for (const [name, capability] of [
    ['observe', observe],
    ['propose', propose],
  ] as const) {
    const server = createServer({ allowHalfOpen: true }, (socket) => {
      let received = ''
      socket.on('error', () => socket.destroy())
      socket.setTimeout(1000, () => socket.destroy())
      socket.setEncoding('utf8').on('data', (chunk: string) => {
        received += chunk
        if (received.length > 1024) socket.destroy()
      })
      socket.on('end', () => {
        const frame = { version: 1, environment: 'testnet', session_id: session, origin }
        if (received !== `${JSON.stringify(frame)}\n`) socket.destroy()
        else socket.end(`${JSON.stringify({ ...frame, capability })}\n`)
      })
    })
    const path = join(directory, name)
    listeners.push(server)
    server.listen(path)
    await once(server, 'listening')
    chmodSync(path, 0o600)
  }
  let trial = ''
  let revised = false
  let requestIds: string[] = []
  let receiptsRead = 0
  const evidence = 'a'.repeat(64)
  const base = { environment: 'testnet', session_id: session, generation: 1, reconciliation_revision: 2 }

  return {
    origin,
    config: {
      testnetStatusBaseUrl: origin,
      testnetSessionId: session,
      testnetObservationSocket: join(directory, 'observe'),
      testnetProposalSocket: join(directory, 'propose'),
    },
    start(next: string) {
      trial = next
      revised = false
      requestIds = []
      receiptsRead = 0
    },
    async fetch(request: Request) {
      const url = new URL(request.url)
      const frozen = trial === 'native-frozen'
      if (request.headers.get('authorization') !== `Bearer ${request.method === 'GET' ? observe : propose}`) {
        throw new Error('fixture_native_capability_scope')
      }
      if (request.method === 'GET' && url.pathname === `${root}/status`) {
        return Response.json({
          ...base,
          reconciliation_fresh: true,
          private_stream_healthy: true,
          protected: true,
          entry_mode: frozen ? 'freeze' : 'open',
          entry_revision: revised ? 1 : 0,
          managed_pending: 0,
          native_state: 'connected',
          private_reconnects: 0,
          market_queue: 0,
          execution_queue: 0,
          scheduling_allowed: !frozen,
          strategy_grant_active: !frozen,
          strategy_symbols: [symbol],
          strategy_position_actions: 'reverse',
        })
      }
      if (request.method === 'GET' && url.pathname === `${root}/strategy-plan`) {
        if (trial === 'native-unavailable')
          return Response.json({ detail: 'strategy_plan_unavailable' }, { status: 503 })
        if (url.searchParams.getAll('symbol').join() !== symbol)
          return Response.json({ detail: 'invalid_request' }, { status: 422 })
        if (trial === 'native-revision') revised = true
        const asOf = Date.now()
        return Response.json({
          ...base,
          entry_revision: 0,
          as_of_ms: asOf,
          gross_exposure: 0.05,
          turnover: 0.05,
          warnings: [],
          choices: [
            {
              symbol,
              regime: 'trend_up',
              strategy_id: 'sma_cross',
              strategy_version: '1',
              signal_exposure: 0.1,
              window_end_ms: asOf - 60_000,
              funding_observed_at_ms: asOf - 60_000,
              funding_rate: 0.00001,
              evaluation_ref: evidence,
              candle_sha256: evidence,
              reason: 'Reviewed fixture strategy',
            },
          ],
          changes: [
            {
              symbol,
              strategy_id: 'sma_cross',
              current_exposure: -0.05,
              target_exposure: 0,
              proposal_target_exposure: 0.1,
              evidence_ref: evidence,
              reason: 'reverse_requires_recheck',
              steps: [{ phase: 'reduce', delta_exposure: 0.05, target_exposure: 0 }],
            },
          ],
        })
      }
      if (request.method === 'GET' && url.pathname === `${root}/commands/by-request`)
        return Response.json({ detail: 'unknown_order' }, { status: 404 })
      if (url.pathname === `${root}/strategy-requests`) {
        if (request.method === 'POST') {
          const body = (await request.json()) as { request_id?: string; symbols?: string[]; entry_revision?: number }
          const id = body.request_id
          if (typeof id !== 'string') return Response.json({}, { status: 400 })
          requestIds.push(id)
          if (body.symbols?.join() !== symbol || revised || frozen || body.entry_revision !== 0) {
            return Response.json({}, { status: 409 })
          }
          return Response.json(receipt(id, false), { status: 202 })
        }
        if (request.method === 'GET') {
          const id = url.searchParams.get('request_id')
          if (id === null || !requestIds.includes(id)) return Response.json({}, { status: 404 })
          receiptsRead += 1
          return Response.json(receipt(id, true))
        }
      }
      throw new Error('fixture_native_route_forbidden')
    },
    counts: () => ({ requestIds: requestIds.slice(), receiptsRead }),
    async close() {
      await Promise.all(listeners.map((server) => new Promise<void>((resolve) => server.close(() => resolve()))))
      rmSync(directory, { recursive: true, force: true })
    },
  }

  function receipt(id: string, closed: boolean) {
    return {
      environment: 'testnet',
      session_id: session,
      request_id: id,
      native_request_id: `${id}:close`,
      command_id: 'fixture-close',
      command_state: closed ? 'filled' : 'accepted',
      cumulative_filled: closed ? '0.01' : '0',
      outcome: 'awaiting_close',
      reason: null,
      reverse_entry: {
        native_request_id: `${id}:open`,
        command_id: null,
        command_state: null,
        cumulative_filled: null,
      },
    }
  }
}
