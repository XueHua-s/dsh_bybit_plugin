import assert from 'node:assert/strict'
import { prepareRiskDraft, riskPanel } from '../src/client-risk.ts'
import { enRisk } from '../src/client-risk-strings.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const originalFetch = globalThis.fetch
const t = (key: string) => enRisk[key as keyof typeof enRisk] ?? key
const drafts: Array<{ prompt: string; whenDraftExists: string }> = []
const prepareEmergency = prepareRiskDraft({
  get(key) {
    assert.equal(key, 'uiWorkspace')
    return {
      startSession(workspace: unknown, draft: (typeof drafts)[number]) {
        assert.equal(workspace, undefined)
        drafts.push(draft)
      },
    }
  },
})
const view = browserStatusHarness((runtime) => {
  const Component = riskPanel(runtime)
  return () => Component({ t, prepareEmergency })
}, enRisk.riskApprovalButton)

try {
  assert.equal(view.requests.length, 0)
  const outer = view.inspect().find((item) => item.type === 'details')
  const toggle = outer?.props.onToggle as ((event: unknown) => void) | undefined
  assert.ok(toggle)
  toggle({ currentTarget: { open: true } })
  view.render()
  const request = view.requests[0]!
  assert.equal(request.input, '/api/bybit-quant/risk')
  request.respond({
    environment: 'testnet',
    controlConfigured: true,
    simulated: { maxPositionPct: 15, maxDailyLossPct: 5, maxDrawdownPct: 10 },
    native: {
      environment: 'testnet',
      protected: true,
      protection_reason: 'testnet_operator_stop',
      capture_time_ms: Date.now(),
      limits: {
        max_position_usdt: '12',
        max_leverage: '1',
        max_daily_loss_fraction: '0.05',
        max_drawdown_fraction: '0.1',
        max_account_exposure_usdt: '24',
      },
      exposure: null,
      events: [{ at_ms: Date.now(), kind: 'emergency', code: 'freeze_new', symbol: null }],
    },
  })
  await view.settle()
  assert.ok(view.summary().includes('12 USDT') && view.summary().includes('1×'))
  assert.ok(
    view.summary().includes('Fresh, complete exposure evidence is unavailable.') &&
      view.summary().includes('freeze_new'),
  )
  const action = view
    .inspect()
    .filter((item) => item.type === 'button')
    .at(-1)?.props.onClick as (() => void) | undefined
  assert.ok(action)
  action()
  view.render()
  assert.equal(view.requests.length, 1, 'opening the draft does not call any control endpoint')
  assert.equal(drafts.length, 1)
  assert.equal(drafts[0]?.whenDraftExists, 'append')
  assert.match(drafts[0]?.prompt ?? '', /quant_emergency_stop with environment "testnet"/)
  toggle({ currentTarget: { open: false } })
  view.render()
  assert.equal(request.init.signal?.aborted, true)
  toggle({ currentTarget: { open: true } })
  view.render()
  view.requests[1]!.respond({
    environment: 'internal_paper',
    controlConfigured: false,
    simulated: { maxPositionPct: 15, maxDailyLossPct: 5, maxDrawdownPct: 10 },
    native: {
      environment: 'internal_paper',
      protected: true,
      protection_reason: 'restart_requires_reconciliation',
      limits: {
        max_position_usdt: '2000',
        max_leverage: '1',
        max_daily_loss_fraction: '0.05',
        max_drawdown_fraction: '0.1',
        max_account_exposure_usdt: '2000',
      },
      reference: {
        utc_day_start_ms: 1_760_000_000_000,
        observed_at_ms: 1_760_001_000_000,
        daily_reference_usdt: '10000',
        peak_equity_usdt: '10100',
        last_equity_usdt: '9999.99',
      },
      exposure: null,
      events: [
        {
          at_ms: null,
          generation: 7,
          kind: 'protection',
          code: 'restart_requires_reconciliation',
          symbol: null,
          reasons: [],
        },
      ],
    },
  })
  await view.settle()
  assert.ok(view.summary().includes('Session sequence 7') && view.summary().includes('10100 USDT'))
  assert.ok(view.summary().includes(enRisk.riskPaperReference) && view.summary().includes(enRisk.riskSimulated))
  assert.ok(!view.summary().includes(enRisk.riskApprovalButton))
  console.log(
    'ok risk dashboard: paper references, scoped limits and history, abort, and draft-only emergency navigation',
  )
} finally {
  view.unmount()
  globalThis.fetch = originalFetch
}
