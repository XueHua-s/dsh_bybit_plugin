import assert from 'node:assert/strict'
import { setTimeout as delay } from 'node:timers/promises'
import { bybitOAuthSettings } from '../src/client-bybit-oauth.ts'
import {
  BYBIT_OAUTH_ACTION_HEADER,
  BYBIT_CONNECT_PATH,
  BYBIT_OAUTH_PANEL_PATH,
} from '../src/bybit-oauth-panel-contract.ts'
import { settingsPanel } from '../src/client-settings.ts'
import { enSettings } from '../src/client-settings-strings.ts'
import type { DashboardSettings } from '../src/settings-panel-contract.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const originalFetch = globalThis.fetch
const t = (key: string) => enSettings[key as keyof typeof enSettings] ?? key
const client = browserStatusHarness((runtime) => {
  const Panel = settingsPanel(runtime)
  return () => Panel({ t })
}, enSettings.settingsRecheck)

try {
  assert.equal(client.requests.length, 0)
  const toggle = client.inspect().find((node) => node.type === 'details')?.props.onToggle as
    | ((event: unknown) => void)
    | undefined
  assert.ok(toggle)
  toggle({ currentTarget: { open: true } })
  client.render()
  const initial = client.requests[0]!
  assert.equal(initial.input, '/api/bybit-quant/settings')
  initial.respond({
    environment: 'testnet',
    symbol: 'BTCUSDT',
    category: 'linear',
    watchlist: ['ETHUSDT'],
    timeframes: ['240', 'D'],
    backtestFeeBps: 6,
    risk: {
      previewNotionalUsdt: 24,
      aiEnabled: true,
      maxPositionPct: 20,
      maxOpenPositions: 3,
      riskPerTradePct: 1,
      maxDailyLossPct: 3,
      maxDrawdownPct: 15,
    },
    automation: {
      state: 'disabled',
      enabled: false,
      intervalMs: 900000,
      environment: 'testnet',
      mode: 'simulated_decisions_only',
    },
  } satisfies DashboardSettings)
  await client.settle()
  assert.equal(client.requests.length, 2)
  assert.ok(client.summary().includes('ETHUSDT') && client.summary().includes(enSettings.settingsConversation))
  assert.ok(client.summary().includes(enSettings.settingsTestnetChecking))
  const check = client.requests[1]!
  assert.equal(check.input, '/api/bybit-quant/settings?view=permissions')
  assert.equal(check.init.method, undefined)
  check.respond({ environment: 'live', status: 'verified', access: 'read_write', permissions: ['Withdraw'] })
  await client.settle()
  assert.ok(
    client.summary().includes(enSettings.settingsPermissionUnavailable) && !client.summary().includes('Withdraw'),
  )
  client.check()
  client.render()
  const correct = client.requests[2]!
  correct.respond({
    environment: 'testnet',
    status: 'verified',
    access: 'read_only',
    permissions: ['Position'],
    testnet: {
      ipBinding: 'unbound',
      orderPermission: 'not_reported',
      additionalPermissions: 'not_reported',
      availableBalance: 'unavailable',
    },
  })
  await client.settle()
  for (const text of [
    enSettings.settingsCheckVerified,
    'Position',
    enSettings.settingsIpUnbound,
    enSettings.settingsOrderPermission,
    enSettings.settingsScopeNotReported,
    enSettings.settingsTestnetFundsUnverified,
    enSettings.settingsTestnetScopeRequired,
    enSettings.settingsPermissionDetails,
  ]) {
    assert.ok(client.summary().includes(text), text)
  }
  assert.ok(client.inspect().some((node) => node.props.href === 'https://testnet.bybit.com/app/user/api-management'))

  client.check()
  client.render()
  const stale = client.requests[3]!
  const authorized = client.inspect().find((node) => node.props.env === 'testnet')?.props.onAuthorized
  assert.ok(typeof authorized === 'function')
  authorized()
  client.render()
  assert.equal(stale.init.signal?.aborted, true)
  const afterAuthorization = client.requests[4]!
  assert.equal(afterAuthorization.input, check.input)
  afterAuthorization.respond({
    environment: 'testnet',
    status: 'verified',
    access: 'read_write',
    permissions: ['Order', 'Position'],
    testnet: {
      ipBinding: 'unbound',
      orderPermission: 'reported',
      additionalPermissions: 'not_reported',
      availableBalance: 'positive',
    },
  })
  stale.respond({ environment: 'testnet', status: 'credentials_unavailable' })
  await client.settle()
  assert.ok(client.summary().includes(enSettings.settingsTestnetFundsAvailable))
  assert.ok(!client.summary().includes(enSettings.settingsCredentialsMissing))
  assert.ok(!client.summary().includes(enSettings.settingsTestnetScopeRequired))
  assert.ok(client.summary().includes(enSettings.settingsIpUnbound))

  toggle({ currentTarget: { open: false } })
  client.render()
  assert.equal(afterAuthorization.init.signal?.aborted, true)
  assert.equal(client.requests.length, 5)
  console.log('ok settings dashboard: automatic Testnet check, reauthorization, cancellation and environment fence')
} finally {
  client.unmount()
  globalThis.fetch = originalFetch
}

const attempt = 'a'.repeat(32)
const currentAttempt = 'b'.repeat(32)
let authorizationCount = 0
const oauth = browserStatusHarness((runtime) => {
  const Panel = bybitOAuthSettings(runtime)
  return () => Panel({ env: 'testnet', t, onAuthorized: () => authorizationCount++ })
}, enSettings.settingsOAuthConnect)

try {
  const status = oauth.requests[0]!
  assert.equal(status.input, BYBIT_OAUTH_PANEL_PATH)
  assert.equal(status.init.method, undefined)
  status.respond({ connected: false })
  await oauth.settle()
  oauth.check()
  const begin = oauth.requests[1]!
  const headers = new Headers(begin.init.headers)
  assert.equal(begin.input, BYBIT_CONNECT_PATH)
  assert.equal(begin.init.method, 'POST')
  assert.equal(headers.get(BYBIT_OAUTH_ACTION_HEADER), '1')
  const start = JSON.parse(String(begin.init.body)) as { action: string; requestId: string }
  assert.equal(start.action, 'begin')
  assert.match(start.requestId, /^[a-f0-9-]{36}$/u)
  begin.respond({ attempt, stage: 'open_browser', url: 'https://www.bybit.com/oauth' })
  await oauth.settle()
  assert.ok(!oauth.inspect().some((element) => element.type === 'a'), 'rejects a cross-environment consent URL')
  await delay(350)
  const lost = oauth.requests[2]!
  assert.equal(lost.input, `${BYBIT_OAUTH_PANEL_PATH}?attempt=${attempt}`)
  lost.respond({ code: 'not_found' }, 404)
  await oauth.settle()
  assert.ok(oauth.summary().includes(enSettings.settingsOAuthFailed))
  assert.deepEqual(JSON.parse(String(oauth.requests[3]!.init.body)), { action: 'cancel', attempt })
  oauth.requests[3]!.respond({ code: 'not_found' }, 404)
  oauth.check()
  const consentUrl = 'https://testnet.bybit.com/oauth?state=synthetic'
  oauth.requests[4]!.respond({ attempt: currentAttempt, stage: 'enter_token', url: consentUrl })
  await oauth.settle()
  const link = oauth.inspect().find((element) => element.type === 'a')
  assert.equal(link?.props.href, consentUrl)
  assert.equal(link?.props.rel, 'noopener noreferrer')
  const tokenInput = oauth.inspect().find((element) => element.props.id === 'bq-bybit-access-token')
  assert.equal(tokenInput?.props.type, 'password')
  assert.equal(tokenInput?.props.name, undefined)
  const manual = oauth.inspect().filter((element) => element.type === 'form')[1]
  assert.ok(manual && typeof manual.props.onSubmit === 'function')
  assert.equal(manual.props.method, 'post')
  let reset = false
  manual.props.onSubmit({
    preventDefault() {},
    currentTarget: {
      elements: {
        namedItem: (key: string) => (key === tokenInput?.props.id ? { value: 'synthetic-browser-access' } : null),
      },
      reset: () => {
        reset = true
      },
    },
  })
  assert.equal(reset, true)
  const submit = oauth.requests[5]!
  assert.equal(submit.input, BYBIT_CONNECT_PATH)
  assert.equal(submit.init.method, 'POST')
  assert.equal(submit.init.redirect, 'error')
  assert.deepEqual(JSON.parse(String(submit.init.body)), {
    action: 'submit_token',
    attempt: currentAttempt,
    token: 'synthetic-browser-access',
  })
  submit.respond({ attempt: currentAttempt, stage: 'authorizing' })
  await oauth.settle()
  assert.ok(!oauth.inspect().some((element) => element.props.id === tokenInput?.props.id))
  assert.ok(!oauth.summary().includes('synthetic-browser-access'))
  await delay(350)
  oauth.requests[6]!.respond({
    attempt: currentAttempt,
    stage: 'select_account',
    accounts: [{ id: '1001', label: 'Research account · 1001' }],
  })
  await oauth.settle()
  assert.equal(authorizationCount, 0)
  const select = oauth.inspect().find((element) => element.props.children === 'Research account · 1001')
  assert.ok(select && typeof select.props.onClick === 'function')
  select.props.onClick()
  const selection = oauth.requests[7]!
  assert.deepEqual(JSON.parse(String(selection.init.body)), { action: 'select', attempt: currentAttempt, id: '1001' })
  selection.respond({ attempt: currentAttempt, stage: 'authorized' })
  await oauth.settle()
  assert.equal(authorizationCount, 1)
  const linkedStatus = oauth.requests[8]!
  assert.equal(linkedStatus.input, BYBIT_OAUTH_PANEL_PATH)
  linkedStatus.respond({ connected: true, accountId: '1001' })
  await oauth.settle()
  assert.ok(oauth.summary().includes(enSettings.settingsOAuthConnected))
  assert.ok(oauth.summary().includes(enSettings.settingsOAuthReconnect))
  assert.ok(oauth.summary().includes(enSettings.settingsOAuthLinkOwner))
  assert.ok(oauth.summary().includes(`${enSettings.settingsOAuthSelectedAccount} · 1001`))
  assert.equal(oauth.inspect().find((element) => element.type === 'input')?.props.type, 'password')
  console.log('ok settings dashboard: Bybit consent link, explicit account selection and recovery after Host restart')
} finally {
  oauth.unmount()
  globalThis.fetch = originalFetch
}

const codePanel = browserStatusHarness((runtime) => {
  const Panel = bybitOAuthSettings(runtime)
  return () => Panel({ env: 'testnet', t, onAuthorized: () => assert.fail('unexpected grant') })
}, enSettings.settingsOAuthConnect)
try {
  codePanel.requests[0]!.respond({ connected: false })
  await codePanel.settle()
  codePanel.check()
  codePanel.requests[1]!.respond({ attempt, stage: 'enter_token', url: 'https://testnet.bybit.com/oauth' })
  await codePanel.settle()
  const input = codePanel.inspect().find((el) => el.type === 'input')
  assert.equal(input?.props.type, 'password')
  assert.equal(input?.props.name, undefined)
  assert.equal(input?.props.maxLength, 2048)
  assert.equal(input?.props.id, 'bq-bybit-authorization-code')
  const form = codePanel.inspect().find((el) => el.type === 'form')
  assert.ok(form && typeof form.props.onSubmit === 'function')
  let cleared = false
  form.props.onSubmit({
    preventDefault() {},
    currentTarget: {
      elements: { namedItem: (key: string) => (key === input?.props.id ? { value: ' fixture-code ' } : null) },
      reset() {
        cleared = true
      },
    },
  })
  assert.ok(cleared)
  const request = codePanel.requests[2]!
  assert.equal(request.input, BYBIT_CONNECT_PATH)
  assert.equal(request.init.method, 'POST')
  assert.deepEqual(JSON.parse(String(request.init.body)), { action: 'submit_code', attempt, code: 'fixture-code' })
  request.respond({ attempt, stage: 'failed', reason: 'code_exchange' })
  await codePanel.settle()
  assert.ok(codePanel.summary().includes(enSettings.settingsOAuthExchangeFailed))
  assert.ok(!codePanel.summary().includes('fixture-code'))
  assert.ok(!codePanel.inspect().some((el) => el.type === 'input'))
} finally {
  codePanel.unmount()
  globalThis.fetch = originalFetch
}

for (const scenario of [
  { environment: 'live', permissions: ['AccountTransfer'], warn: true },
  { environment: 'live', permissions: ['SubMemberTransfer'], warn: true },
  { environment: 'live', permissions: ['SubMemberTransferList'], warn: true },
  { environment: 'live', permissions: ['Withdraw'], warn: true },
  { environment: 'live', permissions: ['Order', 'Position'], warn: false },
  { environment: 'live', permissions: [], warn: false },
  { environment: 'live', permissions: [], unavailable: true, warn: false },
  { environment: 'testnet', permissions: ['Withdraw'], warn: false },
  { environment: 'demo', permissions: ['Withdraw'], warn: false },
] as const) {
  const view = browserStatusHarness(
    (runtime) => {
      const Panel = settingsPanel(runtime)
      return () => Panel({ t })
    },
    scenario.environment === 'testnet' ? enSettings.settingsRecheck : enSettings.settingsCheck,
  )
  try {
    const toggle = view.inspect().find((node) => node.type === 'details')?.props.onToggle
    assert.ok(typeof toggle === 'function')
    toggle({ currentTarget: { open: true } })
    view.render()
    view.requests[0]!.respond({
      environment: scenario.environment,
      symbol: 'BTCUSDT',
      category: 'linear',
      watchlist: [],
      timeframes: ['60'],
      backtestFeeBps: 6,
      risk: {
        previewNotionalUsdt: 24,
        aiEnabled: false,
        maxPositionPct: 20,
        maxOpenPositions: 3,
        riskPerTradePct: 1,
        maxDailyLossPct: 3,
        maxDrawdownPct: 15,
      },
      automation: {
        state: 'disabled',
        enabled: false,
        intervalMs: 900000,
        environment: 'testnet',
        mode: 'simulated_decisions_only',
      },
    } satisfies DashboardSettings)
    await view.settle()
    if (scenario.environment !== 'testnet') {
      assert.equal(view.requests.length, 1)
      view.check()
      view.render()
    }
    view.requests.at(-1)!.respond(
      'unavailable' in scenario
        ? { environment: scenario.environment, status: 'unavailable' }
        : {
            environment: scenario.environment,
            status: 'verified',
            access: 'read_write',
            permissions: scenario.permissions,
          },
    )
    await view.settle()
    assert.equal(view.summary().includes(enSettings.settingsMainnetWalletScope), scenario.warn)
    assert.equal(
      view
        .inspect()
        .some(
          (node) =>
            node.props.href === 'https://www.bybit.com/en/help-center/article/Introduction-to-the-AI-Subaccount',
        ),
      scenario.warn,
    )
    assert.ok(!view.summary().includes('allowed to trade'))
    assert.ok(
      view.requests.every((entry) => entry.init.method === undefined),
      'permission hint must remain read-only',
    )
  } finally {
    view.unmount()
    globalThis.fetch = originalFetch
  }
}
console.log(
  'ok Mainnet signed-scope explanation requires explicit wallet permission, stays neutral on unknown scope and never appears on Testnet or Demo',
)
