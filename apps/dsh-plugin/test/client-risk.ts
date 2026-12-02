import assert from 'node:assert/strict'
import { prepareRiskDraft, riskPanel } from '../src/client-risk.ts'
import { enRisk, zhRisk } from '../src/client-risk-strings.ts'
import { en, zh } from '../src/client-assets.ts'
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
    accountEnvironment: 'testnet',
    demoControl: null,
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
  const ledger = view.inspect().find((item) => item.type === 'select')
  assert.ok(ledger)
  ;(ledger.props.onChange as (event: unknown) => void)({ target: { value: 'internal_paper' } })
  view.render()
  toggle({ currentTarget: { open: true } })
  view.render()
  view.requests[1]!.respond({
    environment: 'internal_paper',
    accountEnvironment: 'testnet',
    demoControl: null,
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

for (const locale of ['en', 'zh'] as const) {
  const dictionary = locale === 'zh' ? { ...zh, ...zhRisk } : { ...en, ...enRisk }
  const translate = (key: string) => dictionary[key as keyof typeof dictionary] ?? key
  const card = browserStatusHarness((runtime) => {
    const Panel = riskPanel(runtime)
    return () => Panel({ t: translate, prepareEmergency })
  }, dictionary.riskApprovalButton)
  const simulated = { maxPositionPct: 15, maxDailyLossPct: 5, maxDrawdownPct: 10 }
  const entry = {
    control_enabled: true,
    cancellation_enabled: false,
    mode: 'open',
    frozen: false,
    revision: 1,
    managed_pending: 2,
    outside_native_scope: 1,
    other_open_orders: null,
    latest_cancel_outcome: null,
    latest_cancel_reasons: [],
  }
  const demo = {
    environment: 'demo',
    accountEnvironment: 'demo',
    controlConfigured: false,
    simulated,
    native: {
      environment: 'demo',
      protected: true,
      protection_reason: 'demo_observation_only',
      capture_time_ms: Date.now(),
      limits: null,
      exposure: null,
      events: [],
    },
    demoControl: { state: 'unconfigured', entry },
  }
  try {
    const toggle = card.inspect().find((item) => item.type === 'details')!.props.onToggle as (event: unknown) => void
    toggle({ currentTarget: { open: true } })
    card.render()
    card.requests[0]!.respond(demo)
    await card.settle()
    assert.ok(card.summary().includes(dictionary.envDemo) && card.summary().includes(dictionary.riskDemoReadOnly))
    assert.ok(!card.summary().includes(dictionary.riskApprovalButton))
    const refresh = card.inspect().find((item) => item.type === 'button')!.props.onClick as () => void
    refresh()
    card.render()
    const lateDemo = card.requests[1]!
    const choose = card.inspect().find((item) => item.type === 'select')!.props.onChange as (event: unknown) => void
    choose({ target: { value: 'internal_paper' } })
    card.render()
    assert.equal(lateDemo.init.signal?.aborted, true)
    assert.match(card.requests[2]!.input, /environment=internal_paper/u)
    lateDemo.respond({ ...demo, native: { ...demo.native, protection_reason: 'stale-demo-marker' } })
    card.requests[2]!.respond({
      environment: 'internal_paper',
      accountEnvironment: 'demo',
      controlConfigured: false,
      demoControl: null,
      native: null,
      simulated,
    })
    await card.settle()
    assert.ok(!card.summary().includes('stale-demo-marker'))
    choose({ target: { value: 'account' } })
    card.render()
    card.requests[3]!.respond({ ...demo, demoControl: { state: 'unknown', entry: null } })
    await card.settle()
    assert.ok(
      card.summary().includes(dictionary.riskDemoControlUnknown) &&
        card.summary().includes(dictionary.riskDemoPendingUnknown),
    )
    assert.ok(!card.summary().includes(dictionary.riskApprovalButton))
    refresh()
    card.render()
    card.requests[4]!.respond({ ...demo, controlConfigured: true, demoControl: { state: 'available', entry } })
    await card.settle()
    assert.ok(
      card.summary().includes(dictionary.riskDemoControlReady) &&
        card.summary().includes(dictionary.riskDemoCancellationDisabled),
    )
    const button = card
      .inspect()
      .filter((item) => item.type === 'button')
      .at(-1)!.props.onClick as () => void
    const before = card.requests.length
    button()
    card.render()
    assert.equal(card.requests.length, before, 'Demo preparation never dispatches control')
    assert.match(drafts.at(-1)!.prompt, /quant_emergency_stop with environment "demo"/u)
    assert.doesNotMatch(drafts.at(-1)!.prompt, /environment "internal_paper"/u)
    refresh()
    card.render()
    card.requests[5]!.respond({ detail: 'unavailable' }, 503)
    await card.settle()
    assert.ok(
      card.summary().includes(dictionary.riskUnavailable) && !card.summary().includes(dictionary.riskApprovalButton),
    )
  } finally {
    card.unmount()
    globalThis.fetch = originalFetch
  }
}
