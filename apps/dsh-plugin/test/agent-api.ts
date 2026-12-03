import assert from 'node:assert/strict'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createDshApiClient } from '@bybit-quant/quant-api-client'
import { apply } from '../dist/index.js'
import type { PluginContext } from '../src/host-runtime.ts'
import { createTrack } from '../dist/lib/ai.js'
import { recordDecision } from '../dist/lib/ai-accounting.js'
import { createResearchStore } from '../dist/lib/research-team-store.js'
import { initialState } from '../dist/lib/state.js'
import { checkResearchDecisionProjection } from './research-decision-projection.ts'

const root = mkdtempSync(join(tmpdir(), 'bq-agent-api-'))
const origin = 'http://127.0.0.1:3020'
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
const disposers: Array<() => void | Promise<void>> = []
const effect: PluginContext['effect'] = (mount) => {
  const dispose = mount()
  if (dispose !== undefined) disposers.push(dispose)
}
const context: PluginContext = {
  credentials: {
    async resolve() {
      return undefined
    },
  },
  systemPrompt: { section() {} },
  tools: { register() {} },
  effect,
  inject(_services, receive) {
    receive({
      effect,
      connection: {
        fetch: {
          register(route) {
            assert.equal(routes.has(route.path), false)
            routes.set(route.path, route.fetch)
            return () => {
              routes.delete(route.path)
            }
          },
        },
      },
    })
  },
}
const api = createDshApiClient({
  baseUrl: origin,
  fetch: async (input) => {
    assert.ok(input instanceof Request)
    assert.equal(input.credentials, 'same-origin')
    const handler = routes.get(new URL(input.url).pathname)
    assert.ok(handler)
    return await handler(input)
  },
})

try {
  const stateFile = join(root, 'state.json')
  const state = initialState(10000)
  const track = createTrack(10000)
  state.ai = track
  const now = Date.now()
  for (const [index, symbol] of ['ETHUSDT', 'BTCUSDT'].entries()) {
    recordDecision(
      track,
      {
        symbol,
        action: 'flat',
        confidence: 0.6,
        sizePct: 0,
        stopPct: 0,
        takePct: 0,
        horizonHours: 4,
        thesis: 'Observe the range',
        invalidation: 'Check the next window',
      },
      {
        now: now + index,
        price: 100,
        briefHash: 'fixture-private-hash',
        context: { hidden: 'fixture-private-context' },
        gate: null,
        status: 'flat',
      },
    )
  }
  writeFileSync(stateFile, JSON.stringify(state), { mode: 0o600 })
  const research = createResearchStore(join(root, 'research-team'))
  const jobId = '6dfdb70c-8411-4145-9d9a-cb739d72ed85'
  research.append(jobId, 'terminal', {
    jobId,
    state: 'completed',
    startedAt: now,
    request: { symbol: 'ETHUSDT', category: 'linear' },
    proposal: {
      direction: 'flat',
      strategy_id: null,
      target_exposure: 0,
      confidence: 0.6,
      reasoning_summary: 'Retained research reasoning',
      risk_summary: 'Insufficient samples',
      expiry: now + 1000,
      data_timestamp: now,
    },
  })
  research.remember(jobId)
  apply(context, { env: 'testnet', stateFile, aiEnabled: true })
  const agents = await api.agents()
  assert.ok(agents.ok)
  assert.equal(agents.data.environment, 'testnet')
  assert.equal(agents.data.research.state, 'not_configured')
  assert.equal(agents.data.background.enabled, false)
  const observed = await api.decisions({ limit: 1 })
  assert.ok(observed.ok && observed.data.source === 'local_simulation' && observed.data.next_before !== null)
  assert.equal(observed.data.items[0]?.symbol, 'BTCUSDT')
  assert.equal(observed.data.items[0]?.trusted, false)
  assert.doesNotMatch(JSON.stringify(observed.data), /fixture-private/u)
  const page = await api.decisions({ before: observed.data.next_before, limit: 1 })
  assert.ok(page.ok && page.data.source === 'local_simulation')
  assert.equal(page.data.items[0]?.symbol, 'ETHUSDT')
  assert.equal(page.data.next_before, null)
  const sealed = await api.decisions({ source: 'research_team', job_id: jobId })
  assert.ok(sealed.ok && sealed.data.source === 'research_team')
  assert.equal(sealed.data.decision?.id, jobId)
  assert.equal(sealed.data.decision?.trusted, false)
  const mismatch = await api.decisions({ source: 'research_team', before: observed.data.next_before })
  assert.ok(!mismatch.ok && mismatch.status === 422)
  const handler = routes.get('/api/v1/agents/status')
  assert.ok(handler)
  const foreign = await handler(
    new Request(origin + '/api/v1/agents/status', { headers: { Origin: 'https://foreign.invalid' } }),
  )
  assert.equal(foreign.status, 403)
  await checkResearchDecisionProjection(api, routes, join(root, 'research-team'), origin)
} finally {
  api.close()
  for (const dispose of disposers.reverse()) await dispose()
  rmSync(root, { recursive: true, force: true })
}
