/** Normal smoke entry against synthetic public envelopes. No account, credentials or network. */
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const fixture = fileURLToPath(new URL('./fixtures/public-smoke-response.ts', import.meta.url))
const marker = 'SYNTHETIC_RESPONSE_MUST_NOT_BE_LOGGED'

const cases = [
  ['valid', 'passed', 'funding'],
  ['offline', 'skipped', 'ticker'],
  ['coded-offline', 'skipped', 'ticker'],
  ...[403, 408, 429, 502, 503, 504].map((code) => [`http-${code}`, 'skipped', 'ticker']),
  ...[400, 401, 404, 500].map((code) => [`http-${code}`, 'failed', 'ticker']),
  ...[
    'invalid-json',
    'missing-retcode',
    'string-retcode',
    'venue-error',
    'venue-with-http',
    'empty-ticker',
    'wrong-symbol',
    'zero-last',
    'application-error',
    'no-endpoint',
    'wrong-endpoint',
    'huge-code',
  ].map((name) => [name, 'failed', 'ticker']),
  ['bad-bars', 'failed', 'klines'],
  ['empty-instrument', 'failed', 'instrument'],
  ['zero-step', 'failed', 'instrument'],
  ['empty-book', 'failed', 'orderbook'],
  ['crossed-book', 'failed', 'orderbook'],
  ['empty-funding', 'failed', 'funding'],
  ['bad-funding-time', 'failed', 'funding'],
  ['wrong-funding-symbol', 'failed', 'funding'],
]
const complete = 'public_testnet status=passed category=validated_public_responses'
const diagnostic =
  /^public_testnet operation=(ticker|klines|instrument|orderbook|funding) status=(passed|skipped|failed)(?: category=(no_http_response|temporary_http_access|venue_error|invalid_data|invalid_response|http_failure|unclassified_error))?(?: http=\d{3})?(?: retCode=-?\d{1,6})?$/u
let checked = 0
for (const [name, optional, operation] of cases) {
  assert.ok(name && optional && operation)
  for (const strict of [false, true]) {
    const env: NodeJS.ProcessEnv = { ...process.env, BQ_PUBLIC_SMOKE_CASE: name }
    // Nx forces colour; inherited NO_COLOR would make Node warn on stderr before the probe.
    delete env.FORCE_COLOR
    delete env.BYBIT_QUANT_REQUIRE_PUBLIC_TESTNET
    if (strict) env.BYBIT_QUANT_REQUIRE_PUBLIC_TESTNET = '1'
    const result = spawnSync(process.execPath, ['--import', fixture, 'test/smoke.ts'], {
      cwd: root,
      env,
      encoding: 'utf8',
      timeout: 20_000,
    })
    const outcome: string = strict && optional === 'skipped' ? 'failed' : optional
    assert.equal(
      result.status,
      outcome === 'failed' ? 1 : 0,
      `${name}/${strict}: exit must match the observed boundary`,
    )
    assert.ok(result.stderr === '', `${name}/${strict}: failures must not expose raw exceptions`)
    assert.ok(
      !result.stdout.includes(marker) && !result.stdout.includes('https://'),
      `${name}/${strict}: response text and URLs must remain private`,
    )
    const lines = result.stdout.split('\n').filter((line) => line.startsWith('public_testnet '))
    const summary =
      /^public_testnet status=(failed|skipped) category=(request_unavailable|venue_error|invalid_data|invalid_response|http_failure|unclassified_error)$/u
    assert.ok(lines.every((line) => line === complete || diagnostic.test(line) || summary.test(line)))
    assert.equal(lines.includes(complete), outcome === 'passed')
    if (outcome !== 'passed') {
      assert.ok(
        lines
          .filter((line) => line.startsWith('public_testnet operation='))
          .at(-1)
          ?.includes(`operation=${operation} status=${outcome}`),
      )
      assert.ok(lines.at(-1)?.startsWith(`public_testnet status=${outcome} category=`))
    }
    checked += 1
  }
}
console.log(`ok public smoke: ${checked} normal-entry outcomes, bounded diagnostics, no live network`)
