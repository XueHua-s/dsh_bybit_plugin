import assert from 'node:assert/strict'
import { settingsPanel } from '../src/client-settings.ts'
import { enSettings } from '../src/client-settings-strings.ts'
import type { DashboardSettings } from '../src/settings-panel-contract.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const originalFetch = globalThis.fetch
const t = (key: string) => enSettings[key as keyof typeof enSettings] ?? key
const client = browserStatusHarness((runtime) => {
  const Panel = settingsPanel(runtime)
  return () => Panel({ t })
}, enSettings.settingsCheck)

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
  assert.equal(client.requests.length, 1)
  assert.ok(client.summary().includes('ETHUSDT') && client.summary().includes(enSettings.settingsConversation))
  client.check()
  client.render()
  const check = client.requests[1]!
  assert.equal(check.input, '/api/bybit-quant/settings?view=permissions')
  check.respond({ environment: 'live', status: 'verified', access: 'read_write', permissions: ['Withdraw'] })
  await client.settle()
  assert.ok(
    client.summary().includes(enSettings.settingsPermissionUnavailable) && !client.summary().includes('Withdraw'),
  )
  client.check()
  client.render()
  const correct = client.requests[2]!
  correct.respond({ environment: 'testnet', status: 'verified', access: 'read_only', permissions: ['Position'] })
  await client.settle()
  assert.ok(client.summary().includes(enSettings.settingsCheckVerified) && client.summary().includes('Position'))
  toggle({ currentTarget: { open: false } })
  client.render()
  assert.equal(correct.init.signal?.aborted, true)
  assert.equal(client.requests.length, 3)
  console.log('ok settings dashboard: explicit read-only permission check and environment fence')
} finally {
  client.unmount()
  globalThis.fetch = originalFetch
}
