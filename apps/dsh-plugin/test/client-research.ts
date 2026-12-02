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
      thesis_review: {
        frozen: {
          version: 'research-thesis-v1',
          frozen_at_ms: now,
          proposal_sha256: 'a'.repeat(64),
          evidence_sha256: 'b'.repeat(64),
          evidence_ids: [`market:${'c'.repeat(64)}`],
        },
        challenge: {
          proposal_sha256: 'a'.repeat(64),
          evidence_sha256: 'b'.repeat(64),
          counter_case: marker,
          evidence_ids: [`market:${'c'.repeat(64)}`],
          criterion: {
            metric: 'price_return_bps',
            comparator: 'lte',
            threshold_bps: -50,
            horizon_hours: 1,
            due_at_ms: now + 3600000,
            observe_until_ms: now + 3900000,
          },
        },
        outcome: 'invalidated',
        observation: {
          source_job_id: first,
          snapshot_sha256: 'd'.repeat(64),
          observed_at_ms: now + 3600001,
          reference_price: 100,
          observed_price: 99,
          price_return_bps: -100,
          cash_return_bps: 0,
          passive_long_gross_return_bps: -100,
          hypothetical_proposal_gross_return_bps: -5,
          actual_costs_bps: null,
          actual_strategy_net_return_bps: null,
        },
      },
      follow_up_result: {
        outcome: 'met',
        observed_evidence_sha256: '9'.repeat(64),
        observed_window_end_ms: now + 49 * 3_600_000,
        observed_recorded_at_ms: now + 53 * 3_600_000,
        checked_at_ms: now + 53 * 3_600_000,
        observation: {
          kind: 'forecast',
          comparison: { samples: 47, model_mae_bps: '52.2', baseline_mae_bps: '53.9', relation: 'lower' },
        },
      },
      roles: [
        {
          role: 'bull',
          phase: 'complete',
          report: { role: 'bull', stance: 'bullish', summary: marker, limitations: [], evidence_refs: ['market'] },
        },
        {
          role: 'strategy',
          phase: 'complete',
          report: {
            role: 'strategy',
            stance: 'neutral',
            summary: 'Compare the same sample window.',
            limitations: [],
            evidence_refs: ['strategy'],
            reviewed_follow_up: {
              source_job_id: first,
              result_record_sha256: '8'.repeat(64),
              observed_evidence_sha256: '9'.repeat(64),
              outcome: 'met',
              implication: 'Check whether the advantage persists in another independent window.',
            },
            forecast_comparison: {
              samples: 47,
              model_mae_bps: '59.2698735',
              baseline_mae_bps: '59.6682312',
              relation: 'lower',
            },
            research_follow_up: {
              option_id: 1,
              check: {
                kind: 'forecast',
                not_before_end_ms: now + 48 * 3_600_000,
                model_version_sha256: '1'.repeat(64),
                paired_samples: 47,
                target_mae_relation: 'lower',
              },
              reason: 'Verify the error comparison on new forecasts.',
            },
          },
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
  assert.ok(view.summary().includes('Independent thesis challenge') && view.summary().includes('≤ -50 bps'))
  assert.ok(
    view.summary().includes('Price invalidation criterion triggered') &&
      view.summary().includes('strategy net returns are unknown'),
  )
  assert.ok(view.inspect().some((node) => node.props.title === 'a'.repeat(64)))
  assert.ok(view.summary().includes('Bull case') && view.summary().includes(marker))
  assert.ok(view.summary().includes('Mean absolute forecast error') && view.summary().includes('47 paired forecasts'))
  assert.ok(view.summary().includes('Follow-up research check') && view.summary().includes('Earliest window end'))
  assert.ok(view.summary().includes('Model MAE below the training-mean baseline'))
  assert.ok(view.summary().includes('Verified and met') && view.summary().includes('53.9 bps'))
  assert.ok(view.summary().includes('Cited follow-up result') && view.summary().includes('View original check'))
  assert.ok(view.inspect().some((node) => node.props.title === '9'.repeat(64)))
  assert.ok(view.inspect().some((node) => node.props.title === '59.2698735'))
  assert.ok(
    view.summary().includes('Expired') &&
      view.summary().includes('Conflicting evidence') &&
      !view.summary().includes(first),
  )
  assert.ok(
    !view.inspect().some((node) => node.type === 'script' || Object.hasOwn(node.props, 'dangerouslySetInnerHTML')),
  )
  const originalCheck = view.inspect().find((node) => node.type === 'button' && node.props.title === '8'.repeat(64))
  const openOriginal = originalCheck?.props.onClick as (() => void) | undefined
  assert.ok(openOriginal)
  openOriginal()
  view.render()
  assert.equal(view.requests.at(-1)?.input, `/api/bybit-quant/research-team?job=${first}`)
  event('details', 'onToggle', { currentTarget: { open: false } })
  assert.equal(archive.init.signal?.aborted, true)
  console.log(
    'ok research dashboard: active roles, older job lookup, expired advisory evidence, text rendering and disposal',
  )
} finally {
  view.unmount()
  globalThis.fetch = originalFetch
}
