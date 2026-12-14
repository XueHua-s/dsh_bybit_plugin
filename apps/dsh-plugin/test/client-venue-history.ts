import assert from 'node:assert/strict'
import { en } from '../src/client-assets.ts'
import { venueHistoryPanel } from '../src/client-venue-history.ts'
import { enVenueHistory } from '../src/client-venue-history-strings.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const originalFetch = globalThis.fetch
const t = (key: string) => en[key as keyof typeof en] ?? key
const view = browserStatusHarness((runtime) => {
  const Panel = venueHistoryPanel(runtime)
  return () => Panel({ t, environment: 'testnet' })
}, enVenueHistory.venueNext)

try {
  assert.equal(view.requests.length, 0)
  function submit() {
    const form = view.inspect().find((element) => element.type === 'form')
    assert.ok(form)
    const handler = form.props.onSubmit as (event: { preventDefault(): void }) => void
    handler({ preventDefault() {} })
    view.render()
  }
  submit()
  const initial = view.requests[0]!
  const url = new URL(initial.input, 'http://localhost')
  assert.equal(url.pathname, '/api/bybit-quant/venue-history')
  assert.equal(url.searchParams.get('kind'), 'orders')
  assert.equal(url.searchParams.has('page'), false)
  const start = Number(url.searchParams.get('start_ms'))
  const end = Number(url.searchParams.get('end_ms'))
  const token = 'f'.repeat(32)
  initial.respond({
    ok: true,
    data: {
      environment: 'testnet',
      kind: 'orders',
      start_ms: start,
      end_ms: end,
      next_page: token,
      window_limit_reached: false,
      rows: [
        {
          order_id: 'demo-closed-order',
          symbol: 'BTCUSDT',
          side: 'Buy',
          time_ms: end,
          quantity: '0.001',
          filled_quantity: '0.0001',
          price: '61000.123',
          status: 'Cancelled',
        },
      ],
    },
  })
  await view.settle()
  assert.ok(view.summary().includes('demo-closed-order') && view.summary().includes('61000.123'))
  function checkRegion(name: string, tokens: string[]) {
    const region = view.inspect().find((node) => node.props.className === 'bq-account-scroll')
    assert.ok(region)
    assert.equal(region.props.role, 'region')
    assert.equal(region.props.tabIndex, 0)
    assert.equal(region.props['aria-label'], name)
    assert.equal(view.inspect().find((node) => node.type === 'table')?.props['aria-label'], name)
    const cells = view.inspect().filter((node) => node.type === 'td')
    for (const financialToken of tokens)
      assert.ok(
        cells.some((cell) => cell.props.children === financialToken),
        `complete financial token: ${financialToken}`,
      )
    assert.ok(
      view
        .inspect()
        .filter((node) => node.type === 'th')
        .every((node) => node.props.scope === 'col'),
    )
  }
  checkRegion(enVenueHistory.venueOrders, ['BTCUSDT', en.sideBuy, '0.001', '61000.123'])
  assert.ok(
    view
      .inspect()
      .some(
        (node) =>
          node.type === 'code' &&
          node.props.className === 'bq-account-id' &&
          node.props.children === 'demo-closed-order',
      ),
  )
  const next = view.inspect().find((element) => element.type === 'button' && element.props.type === 'button')
  assert.ok(next)
  ;(next.props.onClick as () => void)()
  view.render()
  const paging = view.requests[1]!
  const nextQuery = new URL(paging.input, 'http://localhost').searchParams
  assert.equal(nextQuery.get('page'), token)
  assert.equal(nextQuery.get('start_ms'), String(start))
  assert.equal(nextQuery.get('end_ms'), String(end))
  const menu = view.inspect().find((element) => element.type === 'select')
  assert.ok(menu)
  ;(menu.props.onChange as (event: unknown) => void)({ target: { value: 'fills' } })
  view.render()
  assert.ok(paging.init.signal?.aborted)
  paging.respond({ ok: false, code: 'unavailable' })
  await view.settle()
  assert.ok(!view.summary().includes(enVenueHistory.venueUnavailable))
  submit()
  const fills = view.requests[2]!
  assert.match(fills.input, /kind=fills/u)
  assert.doesNotMatch(fills.input, /page=/u)
  const fillQuery = new URL(fills.input, 'http://localhost').searchParams
  const orderId = 'fe0ae313-ecb1-4d5c-b4c6-9482b4c0e414'
  const tradeId = 'c3232eae-6e5b-4c13-b1de-fc49561cf249'
  fills.respond({
    ok: true,
    data: {
      environment: 'testnet',
      kind: 'fills',
      start_ms: Number(fillQuery.get('start_ms')),
      end_ms: Number(fillQuery.get('end_ms')),
      next_page: null,
      window_limit_reached: false,
      rows: [
        {
          order_id: orderId,
          trade_id: tradeId,
          symbol: 'BTCUSDT',
          side: 'Sell',
          time_ms: Number(fillQuery.get('end_ms')),
          quantity: '0.002',
          price: '49500.25',
          fee: '-0.00000080',
          fee_currency: 'USDT',
        },
      ],
    },
  })
  await view.settle()
  checkRegion(enVenueHistory.venueFills, ['BTCUSDT', en.sideSell, '0.002', '49500.25', '-0.00000080 USDT'])
  assert.deepEqual(
    view
      .inspect()
      .filter((node) => node.type === 'code')
      .map((node) => node.props.children),
    [orderId, tradeId],
  )
  const details = view.inspect().find((element) => element.type === 'details')
  assert.ok(details)
  ;(details.props.onToggle as (event: unknown) => void)({ currentTarget: { open: false } })
  view.render()
  assert.ok(fills.init.signal?.aborted)
  console.log(
    'ok venue history: explicit query, full financial tokens and fees, named keyboard regions, frozen pagination, cancellation and closing',
  )
} finally {
  view.unmount()
  globalThis.fetch = originalFetch
}
