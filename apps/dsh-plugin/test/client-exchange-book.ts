import assert from 'node:assert/strict'
import { mock } from 'node:test'
import type { MainnetTradingBook } from '@bybit-quant/quant-api-client'
import { en } from '../src/client-assets.ts'
import { exchangeBookPanel } from '../src/client-exchange-book.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const t = (key: string) => en[key as keyof typeof en] ?? key
const setup = (environment: 'demo' | 'testnet' | 'mainnet') =>
  browserStatusHarness((runtime) => {
    const Card = exchangeBookPanel(runtime)
    return () => Card({ t, environment })
  }, en.exchangeBookCheck)
const book = (fields: Partial<MainnetTradingBook> = {}) => ({
  ok: true,
  data: {
    environment: 'mainnet',
    source: 'mainnet_reconciliation',
    session_id: 'observed-fixture',
    generation: 2,
    capture_time_ms: Date.now(),
    valuation_time_ms: Date.now() - 1_000,
    reconciliation_revision: 8,
    reconciliation_complete: true,
    protected: true,
    account_equity_usd: '100',
    available_usdt: '11',
    equity_usdt: '80',
    ledger_balance_usdt: '92.100000004',
    realized_pnl_usdt: '-7.50',
    unrealized_pnl_usdt: null,
    positions: [
      {
        symbol: 'BTCUSDT',
        side: 'sell',
        quantity: '0.001',
        position_index: 0,
        average_entry_price: '9000',
        mark_price: '9500',
        take_profit: '8500',
        stop_loss: '9600',
      },
    ],
    orders: [
      {
        order_id: 'order-fixture',
        symbol: 'BTCUSDT',
        side: 'buy',
        state: 'open',
        quantity: '0.001',
        filled_quantity: '0',
        limit_price: '9500.01',
        reduce_only: true,
      },
    ],
    recent_fills: [
      {
        trade_id: 'fill-fixture',
        order_id: 'filled-order-fixture',
        symbol: 'BTCUSDT',
        side: 'sell',
        quantity: '0.001',
        price: '9000',
        filled_at_ms: Date.now() - 10_000,
      },
    ],
    ...fields,
  } satisfies MainnetTradingBook,
})

const originalFetch = globalThis.fetch
mock.timers.enable({ apis: ['Date', 'setTimeout'], now: 1_795_452_000_000 })
try {
  const card = setup('mainnet')
  assert.equal(card.requests.length, 0)
  assert.ok(card.summary().includes(en.exchangeBookInitial))
  card.check()
  card.render()
  const request = card.requests[0]!
  assert.equal(request.input, '/api/bybit-quant?view=trading-book')
  assert.equal(request.init.method, 'GET')
  assert.equal(request.init.body, undefined)
  assert.equal(request.init.credentials, 'same-origin')
  assert.equal(request.init.cache, 'no-store')
  request.respond(book({ valuation_time_ms: Date.now() - 29_000 }))
  await card.settle()
  for (const displayed of [
    '100 USD',
    '92.100000004 USDT',
    '-7.50 USDT',
    `${en.exchangeUnrealized}—`,
    'order-fixture',
    'filled-order-fixture',
    '9500.01',
    '8500',
    '9600',
    en.exchangeReduceOnly,
    en.mainnetProtected,
  ]) {
    assert.ok(card.summary().includes(displayed), displayed)
  }
  const scrollRegions = card.inspect().filter((node) => node.props.className === 'bq-account-scroll')
  assert.deepEqual(
    scrollRegions.map((node) => [node.props.role, node.props.tabIndex, node.props['aria-label']]),
    [en.positions, en.exchangeOpenOrders, en.exchangeFills].map((name) => ['region', 0, name]),
  )
  const tables = card.inspect().filter((node) => node.type === 'table')
  assert.deepEqual(
    tables.map((node) => node.props['aria-label']),
    [en.positions, en.exchangeOpenOrders, en.exchangeFills],
  )
  const cells = card.inspect().filter((node) => node.type === 'td')
  for (const token of ['BTCUSDT', en.sideBuy, en.sideSell, '0.001', '9500.01', '9000'])
    assert.ok(
      cells.some((cell) => cell.props.children === token),
      `complete financial token: ${token}`,
    )
  const ids = card.inspect().filter((node) => node.type === 'code')
  assert.deepEqual(
    ids.map((node) => [node.props.className, node.props.children]),
    [
      ['bq-account-id', 'order-fixture'],
      ['bq-account-id', 'filled-order-fixture'],
    ],
  )
  mock.timers.tick(1_000)
  assert.ok(card.summary().includes(en.exchangeBookStale))
  assert.ok(!card.summary().includes('order-fixture'))

  card.check()
  card.render()
  card.requests.at(-1)!.respond(book({ reconciliation_complete: false }))
  await card.settle()
  assert.ok(card.summary().includes(en.exchangeBookUnavailable))
  assert.ok(!card.summary().includes('100 USD'))
  card.unmount()

  const testnet = setup('testnet')
  testnet.check()
  testnet.render()
  testnet.requests.at(-1)!.respond(book())
  await testnet.settle()
  assert.ok(testnet.summary().includes(en.exchangeBookUnavailable))
  testnet.check()
  testnet.render()
  const testnetData = {
    ...book().data,
    source: 'testnet_reconciliation',
    environment: 'testnet',
    orders: [],
    recent_fills: [],
  }
  testnet.requests.at(-1)!.respond({ ok: true, data: testnetData })
  await testnet.settle()
  assert.ok(testnet.summary().includes(en.exchangeNoOrders) && testnet.summary().includes(en.exchangeNoFills))
  testnet.unmount()

  const demo = setup('demo')
  demo.check()
  demo.render()
  demo.requests.at(-1)!.respond({
    ok: true,
    data: {
      ...book().data,
      environment: 'demo',
      source: 'demo_reconciliation',
      recent_fills: null,
    },
  })
  await demo.settle()
  assert.ok(demo.summary().includes('100 USD') && demo.summary().includes(en.envDemo))
  assert.ok(demo.summary().includes(en.exchangeFills) && demo.summary().includes(en.exchangeFillUnavailable))
  demo.check()
  demo.render()
  demo.requests.at(-1)!.respond({
    ok: true,
    data: { ...book().data, environment: 'demo', source: 'demo_reconciliation', recent_fills: [] },
  })
  await demo.settle()
  assert.ok(demo.summary().includes(en.exchangeNoFills) && !demo.summary().includes(en.exchangeFillUnavailable))
  demo.check()
  demo.render()
  demo.requests
    .at(-1)!
    .respond({ ok: true, data: { ...book().data, environment: 'demo', source: 'demo_reconciliation' } })
  await demo.settle()
  assert.ok(demo.summary().includes('filled-order-fixture'))
  demo.check()
  demo.render()
  demo.requests.at(-1)!.respond({ detail: 'missing market valuation' }, 503)
  await demo.settle()
  assert.ok(demo.summary().includes(en.exchangeBookUnavailable) && !demo.summary().includes(en.exchangeNoFills))
  demo.unmount()
  console.log(
    'ok exchange book: isolated owner, read-only refresh, exact tokens, named keyboard regions, protected state, fills and expiry',
  )
} finally {
  mock.timers.reset()
  globalThis.fetch = originalFetch
}
