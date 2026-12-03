import assert from 'node:assert/strict'
import { legacyToolFixture } from './legacy-market-tool-fixture.ts'
import { outputValidator } from './native-tool-contract-check.ts'
import { matchesOutputSchema } from './tool-output-schema.ts'
import type { ToolDefinition, ToolSpec } from '../src/host-runtime.ts'

const names = [
  'bybit_market',
  'bybit_trade',
  'quant_backtest',
  'quant_paper',
  'bybit_instruments',
  'quant_watchlist',
  'quant_signals',
]
const fixture = legacyToolFixture()
let checked = 0
let rejectedMutations = 0
const record = (value: unknown): Record<string, unknown> => {
  assert.ok(value !== null && typeof value === 'object' && !Array.isArray(value))
  return value as Record<string, unknown>
}
const definition = (name: string): ToolDefinition => {
  const tool = fixture.tools.get(name)
  assert.ok(tool)
  return tool
}
function schemaSubset(schema: Record<string, unknown>) {
  const allowed = new Set(['type', 'oneOf', 'properties', 'required', 'additionalProperties', 'items', 'enum', 'const'])
  for (const key of Object.keys(schema)) assert.ok(allowed.has(key), `unsupported output schema keyword ${key}`)
  if (schema.type === 'object') {
    assert.equal(schema.additionalProperties, false)
    for (const child of Object.values(record(schema.properties))) schemaSubset(record(child))
  }
  if (schema.type === 'array') schemaSubset(record(schema.items))
  if (Array.isArray(schema.oneOf)) for (const child of schema.oneOf) schemaSubset(record(child))
}
function* incompleteResults(schema: Record<string, unknown>, value: unknown): Generator<unknown> {
  if (Array.isArray(schema.oneOf)) {
    const branch = schema.oneOf.find((candidate) => matchesOutputSchema(record(candidate), value))
    assert.ok(branch)
    yield* incompleteResults(record(branch), value)
  } else if (schema.type === 'object') {
    const current = record(value)
    yield { ...current, extra: true }
    for (const key of schema.required as string[]) {
      const copy = { ...current }
      delete copy[key]
      yield copy
    }
    for (const [key, child] of Object.entries(current))
      for (const changed of incompleteResults(record(record(schema.properties)[key]), child))
        yield { ...current, [key]: changed }
  } else if (schema.type === 'array') {
    assert.ok(Array.isArray(value))
    yield [...value, { undeclared: true }]
    if (value.length > 0)
      for (const changed of incompleteResults(record(schema.items), value[0])) yield [changed, ...value.slice(1)]
  } else {
    yield { invalid: true }
  }
}
async function call(name: string, args: Record<string, unknown>) {
  const tool = definition(name)
  const value = await tool.execute(args, {})
  const validate = outputValidator(tool)
  assert.equal(validate(value), true, `${name} actual output must match its declared contract`)
  assert.equal(validate({ ...record(value), extra: true }), false)
  for (const changed of incompleteResults(tool.output.schema, value)) {
    assert.equal(validate(changed), false, `${name}: incomplete or wrong nested result accepted`)
    rejectedMutations++
  }
  checked++
  return record(value)
}
async function invalid(name: string, args: Record<string, unknown>) {
  const before = fixture.counts()
  const bytes = fixture.bytes()
  await assert.rejects(() => definition(name).execute(args, {}))
  assert.deepEqual(fixture.counts(), before, `${name} invalid input caused a read`)
  assert.equal(fixture.bytes(), bytes, `${name} invalid input mutated state`)
  checked++
}
try {
  for (const name of names) {
    const tool = definition(name)
    outputValidator(tool)
    schemaSubset(tool.output.schema)
    const required = {
      bybit_market: { kind: 'ticker' },
      bybit_trade: { action: 'cancel_all' },
      quant_backtest: { strategy: 'ma_cross' },
      quant_paper: { action: 'reset' },
      bybit_instruments: {},
      quant_watchlist: { action: 'set', symbols: ['BTCUSDT'] },
      quant_signals: {},
    }[name]
    assert.ok(required)
    await invalid(name, { ...required, extra: true })
    for (const [key, raw] of Object.entries(record(tool.parameters.properties))) {
      const schema = record(raw)
      const bad = schema.type === 'string' ? false : schema.type === 'array' ? [false] : 'wrong-type'
      await invalid(name, { ...required, [key]: bad })
    }
    for (const primitiveInput of [null, [], 'wrong-type', 1]) {
      const primitive = await tool.execute(primitiveInput as unknown as Record<string, unknown>, {})
      assert.deepEqual(primitive, { ok: false, code: 'invalid_arguments' })
      assert.equal(outputValidator(tool)(primitive), true)
    }
  }
  assert.deepEqual(fixture.counts(), { calls: 0, credentialReads: 0 })
  await assert.rejects(() => definition('bybit_market').execute({ kind: 'nope' }, {}), /kind must be one of/u)
  await assert.rejects(
    () => definition('quant_backtest').execute({ strategy: 'magic' }, {}),
    /strategy must be one of/u,
  )

  for (const category of ['linear', 'spot']) {
    for (const kind of ['ticker', 'kline', 'orderbook', 'instrument']) {
      const result = await call('bybit_market', { kind, category, symbol: '1000pepeusdt', interval: '1h', limit: 30 })
      assert.equal(result.symbol, '1000PEPEUSDT')
      const validate = outputValidator(definition('bybit_market'))
      assert.equal(validate({ ...result, kind: 'not-a-kind' }), false)
      if (kind === 'ticker') {
        assert.equal(result.markPrice, undefined)
        assert.equal(validate({ ...result, last: '100' }), false)
      }
      if (kind === 'kline') assert.equal(record(result.window).bars, 30)
    }
  }
  const funding = await call('bybit_market', { kind: 'funding', symbol: 'ETHUSDC' })
  assert.ok(Array.isArray(funding.history) && funding.history.length === 1)
  fixture.mode({ empty: true })
  assert.deepEqual((await call('bybit_market', { kind: 'kline' })).window, { bars: 0 })
  assert.deepEqual((await call('bybit_market', { kind: 'funding' })).history, [])
  fixture.mode({})
  const { legacyToolContract } = (await import(
    new URL('../dist/lib/legacy-tool-contract.js', import.meta.url).href
  )) as {
    legacyToolContract: (spec: Omit<ToolSpec, 'outputSchema'>) => ToolSpec
  }
  const book = await call('bybit_market', { kind: 'orderbook' })
  const candles = await call('bybit_market', { kind: 'kline', limit: 2 })
  for (const bad of [
    { ...book, bids: [[1, 2, 3]] },
    { ...candles, lastBars: [[0, 1, 2, 3, 4, 5]] },
  ]) {
    assert.equal(outputValidator(definition('bybit_market'))(bad), true, 'DSH subset lacks tuple positions')
    const guarded = legacyToolContract({
      name: 'bybit_market',
      description: 'synthetic tuple check',
      parameters: { type: 'object', properties: {}, additionalProperties: false },
      run: async () => bad,
    })
    await assert.rejects(() => guarded.run({}, {}), /invalid_tool_output/u)
    checked++
  }
  for (const action of ['create', 'cancel', 'cancel_all', 'close']) {
    const before = fixture.counts()
    const blocked = await call('bybit_trade', { action, dryRun: false })
    assert.equal(blocked.code, 'execution_authority_unavailable')
    assert.deepEqual(fixture.counts(), before)
    await invalid('bybit_trade', { action, dryRun: false, extra: true })
  }
  for (const environment of ['demo', 'live'] as const) {
    const isolated = legacyToolFixture(environment)
    try {
      const tool = isolated.tools.get('bybit_trade')
      assert.ok(tool)
      const value = await tool.execute({ action: 'create', dryRun: false }, {})
      assert.equal(record(value).env, environment)
      assert.equal(record(value).code, 'execution_authority_unavailable')
      assert.equal(outputValidator(tool)(value), true)
      assert.deepEqual(isolated.counts(), { calls: 0, credentialReads: 0 })
      checked++
    } finally {
      await isolated.close()
    }
  }
  await call('bybit_trade', { action: 'cancel_all' })
  await call('bybit_trade', { action: 'cancel', symbol: 'BTCUSDT', orderId: 'synthetic-order' })
  for (const orderType of ['Market', 'Limit']) {
    const preview = await call('bybit_trade', {
      action: 'create',
      symbol: 'AAPLUSDT',
      side: 'buy',
      orderType,
      qty: 0.1,
      price: 100,
      reduceOnly: true,
    })
    assert.equal(preview.sent, false)
    assert.equal(preview.symbol, 'AAPLUSDT')
  }
  await call('bybit_trade', { action: 'close', symbol: 'BTCUSDT' })
  for (const strategy of ['ma_cross', 'rsi_reversion', 'breakout']) {
    const result = await call('quant_backtest', { strategy, bars: 120, interval: '1h' })
    assert.equal(record(result.metrics).bars, 120)
    assert.equal(outputValidator(definition('quant_backtest'))({ ...result, strategy: 'magic' }), false)
  }
  await call('quant_paper', { action: 'status' })
  const bought = await call('quant_paper', { action: 'buy', symbol: 'BTCUSDT', notionalUsd: 100, note: 'synthetic' })
  assert.ok(Number(record(bought.filled).qty) > 0)
  await call('quant_paper', { action: 'status' })
  await call('quant_paper', { action: 'sell', symbol: 'BTCUSDT' })
  await call('quant_paper', { action: 'reset' })
  const persisted = fixture.bytes()
  assert.ok(persisted)
  const legacy = JSON.parse(persisted) as Record<string, unknown>
  record(legacy.paper).trades = [
    { time: 1796284800000, side: 'buy', category: 'spot', symbol: 'ETHUSDC', qty: 1, price: 100, feeUsd: 0.1 },
  ]
  fixture.seed(legacy)
  fixture.setup()
  const old = await call('quant_paper', { action: 'status' })
  assert.equal(record(old.book).currency, 'USDT')
  const rows = record(old.book).recentTrades
  assert.ok(Array.isArray(rows))
  assert.equal(rows[0].note, undefined)
  assert.equal(fixture.bytes(), JSON.stringify(legacy), 'read must not migrate legacy state')

  for (const category of ['linear', 'spot']) await call('bybit_instruments', { category, limit: 200 })
  assert.deepEqual((await call('bybit_instruments', { search: 'NOTLISTED' })).instruments, [])
  await call('quant_watchlist', { action: 'list' })
  await call('quant_watchlist', { action: 'set', symbols: ['BTCUSDT'] })
  await call('quant_watchlist', { action: 'list' })
  await call('quant_watchlist', { action: 'add', symbol: 'AAPLUSDT' })
  await call('quant_watchlist', { action: 'add', symbol: 'AAPLUSDT' })
  await call('quant_watchlist', { action: 'remove', symbol: 'AAPLUSDT' })
  const unselected = await call('quant_signals', {})
  assert.deepEqual(unselected.symbols, [])
  const signals = await call('quant_signals', { symbols: ['BTCUSDT'], timeframes: ['1h', '4h'] })
  assert.ok(Array.isArray(signals.symbols) && signals.symbols.length === 1)
  fixture.mode({ short: true })
  const short = await call('quant_signals', { symbols: ['BTCUSDT'], timeframes: ['60'] })
  const shortSymbols = short.symbols
  assert.ok(Array.isArray(shortSymbols))
  const shortFrames = record(shortSymbols[0]).frames
  assert.ok(Array.isArray(shortFrames))
  assert.match(String(record(shortFrames[0]).error), /only 50 candles/u)
  await assert.rejects(() => definition('quant_backtest').execute({ strategy: 'ma_cross' }, {}), /only 50 candles/u)
  await call('quant_watchlist', { action: 'remove', symbol: 'BTCUSDT' })
  fixture.setup(['BTCUSDT'])
  const configured = await call('quant_watchlist', { action: 'list' })
  assert.equal(configured.source, 'plugin config allow-list')
  fixture.mode({ unavailable: true })
  await assert.rejects(() => definition('bybit_market').execute({ kind: 'ticker' }, {}))
  console.log(
    `ok legacy tool contracts: ${checked} real-entry cases, ${rejectedMutations} rejected output mutations, seven closed schemas, no live network`,
  )
} finally {
  await fixture.close()
}
