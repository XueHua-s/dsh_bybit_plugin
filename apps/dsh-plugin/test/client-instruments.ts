import assert from 'node:assert/strict'
import { enInstruments } from '../src/client-instrument-strings.ts'
import { instrumentsPanel } from '../src/client-instruments.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const t = (key: string) => enInstruments[key as keyof typeof enInstruments] ?? key
const originalFetch = globalThis.fetch
const eth = { category: 'spot', symbol: 'ETHUSDT' }
const btc = { category: 'linear', symbol: 'BTCUSDT' }
const revision = 'a'.repeat(64)
const marketRow = (symbol: string, override: object = {}) => ({
  symbol,
  status: 'Trading',
  qtyStep: '0.00000001',
  tickSize: '0.10',
  minOrderQty: '0.1',
  minOrderAmount: '5',
  quoteCoin: 'USDT',
  ...override,
})
const result = (category: string, rows: ReturnType<typeof marketRow>[]) => ({
  ok: true,
  environment: 'testnet',
  dataEnvironment: 'testnet',
  category,
  total: rows.length,
  observedAt: Date.now(),
  rows,
})

try {
  const view = browserStatusHarness((runtime) => {
    const Component = instrumentsPanel(runtime)
    return () => Component({ t })
  }, enInstruments.instrumentSave)
  const node = (predicate: (node: ReturnType<typeof view.inspect>[number]) => boolean) => {
    const matched = view.inspect().find(predicate)
    assert.ok(matched)
    return matched
  }
  const event = (
    match: (node: ReturnType<typeof view.inspect>[number]) => boolean,
    name: string,
    ...args: unknown[]
  ) => {
    const handler = node(match).props[name] as (...values: unknown[]) => void
    handler(...args)
    view.render()
  }
  assert.equal(view.requests.length, 0)
  event((element) => element.type === 'details', 'onToggle', { currentTarget: { open: true } })
  assert.deepEqual(
    view.requests.map((row) => row.input),
    ['/api/bybit-quant/instruments?category=linear&q=&page=0', '/api/bybit-quant/instruments/watchlist'],
  )
  view.requests[1]!.respond({ ok: true, environment: 'testnet', entries: [], revision })
  view.requests[0]!.respond(result('linear', [marketRow('BTCUSDT'), marketRow('NEXTUSDT', { status: 'PendingOpen' })]))
  await view.settle()
  assert.ok(view.summary().includes('0.00000001') && view.summary().includes(enInstruments.instrumentPending))
  assert.equal(node((item) => item.props['aria-label'] === 'Watch NEXTUSDT').props.disabled, true)
  event((item) => item.props['aria-label'] === 'Watch BTCUSDT', 'onChange')

  event((item) => item.type === 'select', 'onChange', { target: { value: 'spot' } })
  const priorRequest = view.requests.at(-1)!
  event((item) => item.props.type === 'search', 'onChange', { target: { value: 'ETH/USDT' } })
  event((item) => item.type === 'form', 'onSubmit', { preventDefault() {} })
  assert.equal(priorRequest.init.signal?.aborted, true)
  const search = view.requests.at(-1)!
  assert.equal(search.input, '/api/bybit-quant/instruments?category=spot&q=ETH%2FUSDT&page=0')
  priorRequest.respond(result('spot', [marketRow('WRONGUSDT')]))
  search.respond(result('spot', [marketRow('ETHUSDT')]))
  await view.settle()
  assert.ok(!view.summary().includes('WRONGUSDT'))
  event((item) => item.props['aria-label'] === 'Watch ETHUSDT', 'onChange')
  assert.ok(view.summary().includes('BTCUSDT · USDT perpetuals') && view.summary().includes('ETHUSDT · Spot'))
  view.check()
  view.render()
  const write = view.requests.at(-1)!
  assert.equal(write.input, '/api/bybit-quant/instruments/watchlist/save')
  assert.equal(write.init.method, 'POST')
  assert.deepEqual(JSON.parse(String(write.init.body)), { environment: 'testnet', entries: [btc, eth], revision })
  write.respond({ ok: true, environment: 'testnet', entries: [btc, eth], revision: 'b'.repeat(64) })
  await view.settle()
  assert.ok(view.summary().includes(enInstruments.instrumentSaved))
  view.unmount()
  console.log(
    'ok instrument Client: isolated filters, late response cancellation, selection across categories and explicit save',
  )
} finally {
  globalThis.fetch = originalFetch
}
