import assert from 'node:assert/strict'
import { enResearch } from '../src/client-research-strings.ts'
import { researchPanel } from '../src/client-research.ts'
import type { ResearchPanelJob } from '../src/research-panel-contract.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const t = (key: string) => enResearch[key as keyof typeof enResearch] ?? key
const originalFetch = globalThis.fetch
const first = '394156cd-99e4-4832-bd76-79366904f281'
const second = '114156cd-99e4-4832-bd76-79366904f281'
const now = Date.now()
const job: ResearchPanelJob = {
  jobId: first,
  state: 'running',
  startedAt: now - 6000,
  reason: null,
  instrument: { category: 'linear', symbol: 'BTCUSDT' },
  model: { provider: 'fixture', model: 'selected' },
  roles: [{ role: 'market', phase: 'running', report: null }],
  proposal: null,
}
const view = browserStatusHarness((runtime) => {
  const Component = researchPanel(runtime)
  return () => Component({ t })
}, enResearch.researchLatest)

try {
  function event(type: string, name: string, ...args: unknown[]) {
    const target = view.inspect().find((node) => node.type === type)
    const handler = target?.props[name] as ((...values: unknown[]) => void) | undefined
    assert.ok(handler)
    handler(...args)
    view.render()
  }

  assert.equal(view.requests.length, 0)
  event('details', 'onToggle', { currentTarget: { open: true } })
  const latest = view.requests[0]!
  assert.equal(latest.input, '/api/bybit-quant/research-team')
  latest.respond({ ok: true, environment: 'testnet', job })
  await view.settle()
  assert.ok(view.summary().includes('Market analysis') && view.summary().includes('fixture / selected'))
  assert.ok(view.summary().includes('Running') && !view.summary().includes('Research proposal'))

  event('input', 'onChange', { target: { value: first } })
  event('form', 'onSubmit', { preventDefault() {} })
  const pending = view.requests.at(-1)!
  assert.equal(pending.input, `/api/bybit-quant/research-team?job=${first}`)
  event('input', 'onChange', { target: { value: second } })
  event('form', 'onSubmit', { preventDefault() {} })
  assert.equal(pending.init.signal?.aborted, true)
  pending.respond({ ok: true, environment: 'testnet', job })
  const archive = view.requests.at(-1)!
  const marker = '<script>fixture report</script>'
  archive.respond({
    ok: true,
    environment: 'testnet',
    job: {
      ...job,
      jobId: second,
      state: 'completed',
      roles: [
        {
          role: 'bull',
          phase: 'complete',
          report: { role: 'bull', stance: 'bullish', summary: marker, limitations: [], evidence_refs: ['market'] },
        },
      ],
      proposal: {
        direction: 'flat',
        strategy_id: null,
        target_exposure: 0,
        confidence: 0.6,
        reasoning_summary: 'Conflicting evidence',
        risk_summary: 'Flat exposure',
        expiry: now - 1,
        data_timestamp: now - 300000,
      },
    },
  })
  await view.settle()
  assert.ok(view.summary().includes('Bull case') && view.summary().includes(marker))
  assert.ok(
    view.summary().includes('Expired') &&
      view.summary().includes('Conflicting evidence') &&
      !view.summary().includes(first),
  )
  assert.ok(
    !view.inspect().some((node) => node.type === 'script' || Object.hasOwn(node.props, 'dangerouslySetInnerHTML')),
  )
  event('details', 'onToggle', { currentTarget: { open: false } })
  assert.equal(archive.init.signal?.aborted, true)
  console.log(
    'ok research dashboard: active roles, older job lookup, expired advisory evidence, text rendering and disposal',
  )
} finally {
  view.unmount()
  globalThis.fetch = originalFetch
}
