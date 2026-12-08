/** Real registered Host + scheduler + private paper SDK, using only a loopback synthetic service. */
import assert from 'node:assert/strict'
import { chmodSync, mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:http'
import { createServer as createUnixServer } from 'node:net'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import type { PaperAiCycleReceipt, PaperAiCycleRequest, PaperRiskObservation } from '@bybit-quant/quant-api-client'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.js'
import type { AgentServices } from '../src/lib/ai-agent-services.js'
import { apply } from '../dist/index.js'
import { checkedAiOutput } from '../dist/lib/ai-tool-output.js'
import { validToolArguments } from '../dist/lib/tool-arguments.js'
import { record } from '../dist/lib/research-team-contract.js'
import { fixture } from './ai-paper-tool-fixture.ts'

export async function checkPaperToolContracts(realFetch: typeof fetch): Promise<void> {
  const directory = mkdtempSync(`${process.platform === 'darwin' ? '/private/tmp' : '/tmp'}/bq-ai-contract-`)
  chmodSync(directory, 0o700)
  const socketPath = join(directory, 's')
  const session = 'synthetic-paper-contract'
  const capability = 'synthetic-private-paper-contract-capability'
  let disposition: PaperAiCycleReceipt['status'] = 'filled',
    wrongIdentity = false,
    riskAvailable = true
  let fixtureReads = 0,
    submissions = 0
  let latest: PaperAiCycleRequest | undefined
  const risk: PaperRiskObservation = {
    environment: 'internal_paper',
    session_id: session,
    source: 'synthetic_native',
    capture_time_ms: 1,
    generation: 1,
    protected: false,
    protection_reason: null,
    reconciliation_complete: true,
    valuation_time_ms: 1,
    reference: null,
    events: [],
    exposure: {
      equity_usdt: '10000',
      gross_position_usdt: '0',
      net_position_usdt: '0',
      position_count: 0,
      daily_loss_usdt: '0',
      drawdown_usdt: '0',
      reserved_usdt: '0',
    },
    limits: {
      max_position_usdt: '1000',
      max_leverage: '1',
      max_daily_loss_fraction: '0.02',
      max_drawdown_fraction: '0.1',
      max_account_exposure_usdt: '1000',
    },
  }
  const receipt = (): PaperAiCycleReceipt => ({
    schema_version: '1',
    request_id: wrongIdentity ? 'unrelated' : latest!.request_id,
    payload_digest: latest!.payload_digest,
    decision_id: latest!.decision.decision_id,
    status: disposition,
    reason: disposition === 'filled' ? null : 'synthetic_refusal',
    command_id: null,
    native_client_order_id: null,
  })
  const http = createServer((request, response) => {
    assert.equal(request.headers.authorization, `Bearer ${capability}`)
    assert.ok(!Object.keys(request.headers).some((key) => key.startsWith('x-bapi')))
    const chunks: Buffer[] = []
    request.on('data', (chunk: Buffer) => chunks.push(chunk))
    request.on('end', () => {
      response.setHeader('content-type', 'application/json')
      if (request.url?.includes('/fixtures/')) {
        fixtureReads++
        response.end(JSON.stringify(fixture))
        return
      }
      if (request.url?.endsWith('/risk')) {
        if (!riskAvailable) response.writeHead(503).end('{"detail":"service_unavailable"}')
        else response.end(JSON.stringify(risk))
        return
      }
      assert.ok(request.url?.includes('/ai-cycles'))
      if (request.method === 'POST') {
        submissions++
        latest = JSON.parse(Buffer.concat(chunks).toString()) as PaperAiCycleRequest
        assert.equal(latest.environment, 'internal_paper')
        assert.equal(latest.session_id, session)
        response.statusCode = 202
      }
      response.end(JSON.stringify(receipt()))
    })
  })
  await new Promise<void>((resolve) => http.listen(0, '127.0.0.1', resolve))
  const address = http.address()!
  assert.ok(typeof address !== 'string')
  const origin = `http://127.0.0.1:${address.port}`
  const broker = createUnixServer({ allowHalfOpen: true }, (socket) => {
    let frame = ''
    socket.setEncoding('utf8').on('data', (data: string) => {
      frame += data
    })
    socket.on('end', () => {
      assert.deepEqual(JSON.parse(frame), { version: 1, environment: 'internal_paper', session_id: session, origin })
      socket.end(
        JSON.stringify({ version: 1, environment: 'internal_paper', session_id: session, origin, capability }) + '\n',
      )
    })
  })
  await new Promise<void>((resolve) => broker.listen(socketPath, resolve))
  chmodSync(socketPath, 0o600)
  const interceptedFetch = globalThis.fetch
  globalThis.fetch = async (input, init) => {
    assert.equal(
      new URL(input instanceof Request ? input.url : String(input)).origin,
      origin,
      'paper research must stay on its isolated service',
    )
    return realFetch(input, init)
  }
  let hostNumber = 0
  async function run(action: 'long' | 'flat', expected: string, malformedChecks = false) {
    let stage = 'mount'
    const logs: string[] = []
    const tools = new Map<string, ToolDefinition>()
    const disposers: Array<() => void | Promise<void>> = []
    const call = async (name: string, args: Record<string, unknown>) => {
      stage = name
      const tool = tools.get(name)!
      const value = await tool.execute(args, {})
      assert.equal(validToolArguments(tool.output.schema, value), true, `${name}: ${JSON.stringify(value)}`)
      return record(value)
    }
    let resolveResult!: (value: Record<string, unknown>) => void, rejectResult!: (error: unknown) => void
    const result = new Promise<Record<string, unknown>>((resolve, reject) => {
      resolveResult = resolve
      rejectResult = reject
    })
    let idle = Promise.resolve()
    const agents: AgentServices = {
      agentDefaultModel: { currentSelection: () => ({ provider: 'synthetic', model: 'no-model-execution' }) },
      agents: {
        async create(options) {
          const evidence = fixture.candidates[0]!.selector_evidence[0]!
          const args = {
            cycleId: options.sessionId,
            symbol: 'ALPHAUSDT',
            action,
            targetExposure: action === 'flat' ? 0 : 0.1,
            strategyId: evidence.strategy_id,
            strategyVersion: evidence.version,
            evidenceDigest: evidence.evidence_digest,
          }
          return {
            agent: {
              followup() {
                idle = (async () => {
                  if (malformedChecks) {
                    const before = [fixtureReads, submissions]
                    for (const bad of [
                      { ...args, extra: true },
                      { ...args, targetExposure: '0.1' },
                    ])
                      assert.deepEqual(await call('quant_decide_background', bad), {
                        ok: false,
                        code: 'invalid_arguments',
                      })
                    await assert.rejects(
                      () => call('quant_decide_background', { ...args, targetExposure: -0.1 }),
                      /do not agree/,
                    )
                    assert.deepEqual([fixtureReads, submissions], before)
                    assert.deepEqual((await call('quant_brief', {})).selectedCandidates, [])
                    const selected = await call('quant_brief', { symbols: ['ALPHAUSDT'] })
                    assert.equal(record(selected.account).equity_usdt, '10000')
                    riskAvailable = false
                    assert.equal((await call('quant_brief', { symbols: ['ALPHAUSDT'] })).code, 'paper_risk_unavailable')
                    riskAvailable = true
                  }
                  const value = await call('quant_decide_background', args)
                  assert.equal(value.status, expected)
                  assert.equal(value.accepted, expected === 'open' || expected === 'flat')
                  if (value.paperReceipt !== undefined)
                    assert.throws(
                      () =>
                        checkedAiOutput('decision', {
                          ...value,
                          paperReceipt: { ...record(value.paperReceipt), status: 'fabricated' },
                        }),
                      /invalid_ai_tool_output/,
                    )
                  if (expected !== 'uncertain') {
                    const before = submissions
                    assert.equal((await call('quant_decide_background', args)).duplicate, true)
                    assert.equal(submissions, before)
                  }
                  resolveResult(value)
                })().catch((error: unknown) => {
                  rejectResult(error)
                  throw error
                })
              },
              cancel() {},
              whenIdle: () => idle,
            },
            async dispose() {},
          }
        },
      },
    }
    const ctx: PluginContext = {
      logger: () => ({
        info: (value) => logs.push(value),
        warn: (value) => logs.push(value),
        error: (value) => logs.push(value),
      }),
      tools: {
        register(tool) {
          tools.set(tool.name, tool)
        },
      },
      systemPrompt: { section() {} },
      credentials: {
        async resolve() {
          assert.fail('must never read exchange credentials')
        },
      },
      effect(effect) {
        const dispose = effect()
        if (dispose) disposers.push(dispose)
      },
      inject(_dependencies, use) {
        use({ ...agents, effect: ctx.effect, connection: { fetch: { register() {} } } })
      },
    }
    apply(ctx, {
      env: 'testnet',
      stateFile: join(directory, `state-${hostNumber++}.json`),
      credentialsFile: join(directory, 'absent.json'),
      aiBackgroundLoopEnabled: true,
      aiBackgroundEnvironment: 'internal_paper',
      paperFixtureId: fixture.fixture_id,
      paperBaseUrl: origin,
      paperSessionId: session,
      paperCapabilitySocket: socketPath,
      paperControlEnabled: true,
    })
    const timeout = new AbortController()
    try {
      return await Promise.race([
        result,
        delay(20000, undefined, { signal: timeout.signal }).then(() =>
          assert.fail(`synthetic scheduler did not finish: ${stage}; ${logs.join('; ')}`),
        ),
      ])
    } finally {
      timeout.abort()
      for (const dispose of disposers.toReversed()) await dispose()
    }
  }
  try {
    await run('long', 'open', true)
    await run('flat', 'flat')
    disposition = 'risk_rejected'
    await run('long', 'rejected')
    disposition = 'abstained'
    await run('flat', 'rejected')
    for (const status of ['accepted', 'unknown', 'protected'] as const) {
      disposition = status
      await run('long', 'uncertain')
    }
    wrongIdentity = true
    disposition = 'filled'
    const uncertain = await run('long', 'uncertain')
    assert.equal(record(uncertain.recovery).action, 'query_request')
    assert.equal(uncertain.paperReceipt, undefined)
  } finally {
    globalThis.fetch = interceptedFetch
    await new Promise<void>((resolve) => broker.close(() => resolve()))
    await new Promise<void>((resolve) => http.close(() => resolve()))
    rmSync(directory, { recursive: true, force: true })
  }
}
