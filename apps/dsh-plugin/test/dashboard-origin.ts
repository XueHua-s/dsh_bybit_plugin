import assert from 'node:assert/strict'
import { dashboardOriginAllowed } from '../src/lib/dashboard-origin.ts'

const target = new URL('http://dsh.internal/api/bybit-quant/oauth/actions')

function allowed(headers: Record<string, string>): boolean {
  return dashboardOriginAllowed(new Request(target, { headers }), target)
}

assert.equal(allowed({ 'sec-fetch-site': 'same-origin', origin: target.origin, host: 'dsh.internal' }), true)
assert.equal(allowed({ 'sec-fetch-site': 'same-site', origin: target.origin, host: 'dsh.internal' }), true)
assert.equal(allowed({ 'sec-fetch-site': 'cross-site', origin: 'http://127.0.0.1:50473', host: 'dsh.internal' }), true)
assert.equal(allowed({ 'sec-fetch-site': 'cross-site', origin: 'https://dsh.internal', host: 'dsh.internal' }), true)
assert.equal(
  allowed({ 'sec-fetch-site': 'cross-site', origin: 'http://127.0.0.1:50473', host: '127.0.0.1:8766' }),
  false,
)
assert.equal(allowed({ 'sec-fetch-site': 'cross-site', origin: 'https://evil.example', host: 'dsh.internal' }), false)
assert.equal(allowed({ 'sec-fetch-site': 'cross-site', host: 'dsh.internal' }), false)
assert.equal(allowed({ origin: 'http://127.0.0.1:50473', host: 'evil.example' }), false)
console.log('ok dashboard origin bridge fence')
