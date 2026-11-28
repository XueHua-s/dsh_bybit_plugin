import assert from 'node:assert/strict'
import { venueHistoryPanel } from '../src/client-venue-history.ts'
import { enVenueHistory } from '../src/client-venue-history-strings.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const originalFetch = globalThis.fetch
const t = (key: string) => enVenueHistory[key as keyof typeof enVenueHistory] ?? key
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
  const details = view.inspect().find((element) => element.type === 'details')
  assert.ok(details)
  ;(details.props.onToggle as (event: unknown) => void)({ currentTarget: { open: false } })
  view.render()
  assert.ok(fills.init.signal?.aborted)
  console.log('ok venue history: explicit query, frozen pagination, filter cancellation and closing')
} finally {
  view.unmount()
  globalThis.fetch = originalFetch
}
