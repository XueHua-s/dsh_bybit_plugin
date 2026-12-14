import assert from 'node:assert/strict'

export async function verifyMarketAnalysis({
  now,
  invalid,
  call,
  exchange,
}: {
  now: number
  invalid: { ok: boolean; code: string }
  call: (name: string, args?: Record<string, unknown>, signal?: AbortSignal) => Promise<Record<string, unknown>>
  exchange: { respond: (url: URL, signed: boolean) => unknown }
}) {
  const hourMs = 3_600_000
  const frame = Math.floor(now / hourMs) * hourMs
  const symbol = { symbol: 'BTCUSDT' }
  const makeCandles = (close: (i: number) => number, spread = (_i: number) => 0.05) =>
    Array.from({ length: 101 }, (_, i) => {
      const price = close(i)
      return [
        String(frame - (100 - i) * hourMs),
        String(price),
        String(price + spread(i)),
        String(price - spread(i)),
        String(price),
        '1',
        '100',
      ]
    }).reverse()
  const book = { s: 'BTCUSDT', ts: now, b: [['99.98', '1']], a: [['100.02', '1']] }
  const analysisFixture =
    (bars: string[][], orderBook: unknown = book) =>
    (url: URL, signed: boolean) => {
      assert.equal(signed, false)
      if (url.pathname === '/v5/market/time')
        return { timeSecond: String(now / 1000), timeNano: String(BigInt(now) * 1_000_000n) }
      assert.equal(url.searchParams.get('symbol'), 'BTCUSDT')
      assert.equal(url.searchParams.get('category'), 'linear')
      if (url.pathname === '/v5/market/orderbook') return orderBook
      assert.equal(url.pathname, '/v5/market/kline')
      assert.equal(url.searchParams.get('limit'), '101')
      assert.equal(url.searchParams.get('interval'), '60')
      return { category: 'linear', symbol: 'BTCUSDT', list: bars }
    }

  assert.deepEqual(await call('quant_detect_market_regime', {}), invalid)
  assert.deepEqual(await call('quant_analyze_market', { ...symbol, interval: '1h' }), invalid)
  assert.deepEqual(await call('quant_analyze_market', { ...symbol, env: 'demo' }), invalid)
  assert.deepEqual(await call('quant_analyze_market', symbol, AbortSignal.abort()), { ok: false, code: 'cancelled' })

  const upBars = makeCandles((i) => (i === 100 ? 20 : 100 + i * 0.25))
  exchange.respond = analysisFixture(upBars)
  const detailed = await call('quant_analyze_market', symbol)
  assert.equal(detailed.status, 'ready')
  assert.equal(detailed.close, '124.75', 'drop the current still-open candle')
  assert.deepEqual(detailed.window, { count: 100, firstStartMs: frame - 100 * hourMs, lastCloseMs: frame })
  assert.equal(detailed.researchOnly, true)
  assert.equal(detailed.executionReady, false)
  const classification = await call('quant_detect_market_regime', symbol)
  assert.deepEqual(classification.regime, detailed.regime)
  assert.equal(Object.hasOwn(classification, 'window'), false)
  assert.match(JSON.stringify(detailed.regime), /"trend":"bull".*"breakout":"up".*"pressure":"normal"/)

  exchange.respond = analysisFixture(makeCandles((i) => 150 - i * 0.25))
  assert.match(
    JSON.stringify((await call('quant_detect_market_regime', symbol)).regime),
    /"trend":"bear".*"breakout":"down"/,
  )
  exchange.respond = analysisFixture(makeCandles(() => 100))
  assert.match(
    JSON.stringify((await call('quant_detect_market_regime', symbol)).regime),
    /"trend":"range".*"breakout":"none"/,
  )
  exchange.respond = analysisFixture(
    makeCandles(
      () => 100,
      (i) => (i < 75 ? 2 : 0.02),
    ),
  )
  assert.match(JSON.stringify((await call('quant_detect_market_regime', symbol)).regime), /"volatility":"low"/)
  exchange.respond = analysisFixture(
    makeCandles((i) => (i >= 99 ? 110 : 100)),
    { ...book, a: [] },
  )
  const shocked = (await call('quant_detect_market_regime', symbol)).regime as Record<string, unknown>
  assert.equal(shocked.volatility, 'high')
  assert.equal(shocked.liquidity, 'abnormal')
  assert.equal(shocked.pressure, 'elevated')

  exchange.respond = analysisFixture(upBars, { ...book, ts: now - 31_000 })
  assert.match(JSON.stringify((await call('quant_analyze_market', symbol)).orderBook), /"status":"stale"/)
  exchange.respond = analysisFixture(upBars, { ...book, b: [['101', '1']] })
  assert.match(JSON.stringify((await call('quant_analyze_market', symbol)).orderBook), /"status":"invalid"/)
  exchange.respond = analysisFixture(upBars, {
    ...book,
    b: [
      ['98', '1'],
      ['99', '1'],
    ],
  })
  assert.match(JSON.stringify((await call('quant_analyze_market', symbol)).orderBook), /"status":"invalid"/)
  exchange.respond = analysisFixture(upBars, { ...book, b: [], a: [] })
  assert.match(JSON.stringify((await call('quant_analyze_market', symbol)).orderBook), /"status":"empty"/)
  exchange.respond = analysisFixture(upBars, new Response(JSON.stringify({ retCode: 10000, retMsg: 'untrusted' })))
  assert.match(JSON.stringify((await call('quant_analyze_market', symbol)).orderBook), /"status":"unavailable"/)

  exchange.respond = analysisFixture(upBars.filter((_, i) => i !== 1))
  const staleAnalysis = await call('quant_analyze_market', symbol)
  assert.equal(staleAnalysis.status, 'stale')
  assert.equal(staleAnalysis.close, null)
  assert.match(JSON.stringify(staleAnalysis.regime), /"trend":"unknown"/)
  exchange.respond = analysisFixture(upBars.filter((_, i) => i !== 30))
  assert.equal((await call('quant_analyze_market', symbol)).status, 'gapped')
  exchange.respond = analysisFixture(upBars.slice(0, 50))
  assert.equal((await call('quant_analyze_market', symbol)).status, 'insufficient_history')
  exchange.respond = analysisFixture(
    upBars.map((row, i) => (i === 1 ? row.map((value, field) => (field === 2 ? '1' : value)) : row)),
  )
  assert.equal((await call('quant_analyze_market', symbol)).status, 'invalid_bars')
  exchange.respond = analysisFixture(
    upBars.map((row, i) =>
      i === 2 ? row.map((value, field) => (field === 0 ? String(Number(value) + 1) : value)) : row,
    ),
  )
  assert.equal((await call('quant_analyze_market', symbol)).status, 'invalid_bars')
  exchange.respond = () => new Response(JSON.stringify({ retCode: 10000, retMsg: 'untrusted' }))
  assert.deepEqual(await call('quant_analyze_market', symbol), { ok: false, code: 'market_data_unavailable' })
}
