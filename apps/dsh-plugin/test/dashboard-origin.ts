import assert from 'node:assert/strict'
import { dashboardOriginAllowed, localDashboardOriginAllowed } from '../src/lib/dashboard-origin.ts'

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
assert.equal(localDashboardOriginAllowed(new Request(target), target), false)
const throughDesktop = (headers: Record<string, string>) =>
  localDashboardOriginAllowed(new Request(target, { method: 'POST', headers }), target)
assert.equal(throughDesktop({ host: '127.0.0.1:50473' }), true)
assert.equal(throughDesktop({ host: '[::1]:50473' }), true)
assert.equal(throughDesktop({ host: 'dsh.internal' }), false)
assert.equal(throughDesktop({ host: 'trusted.example' }), false)
assert.equal(throughDesktop({ host: '127.0.0.1:50473', origin: 'null' }), false)
assert.equal(throughDesktop({ host: '127.0.0.1:50473', 'sec-fetch-site': 'cross-site' }), false)
assert.equal(throughDesktop({ host: '127.0.0.1:50473', 'sec-fetch-site': 'same-origin' }), false)
for (const origin of ['http://127.0.0.1:50473', 'http://[::1]:50473', 'https://dsh.internal']) {
  assert.equal(
    localDashboardOriginAllowed(new Request(target, { headers: { origin, host: 'dsh.internal' } }), target),
    true,
  )
}
const remote = new URL('https://trusted.example/api/bybit-quant/oauth/actions')
const request = new Request(remote, { headers: { origin: remote.origin, host: remote.host } })
assert.equal(dashboardOriginAllowed(request, remote), true)
assert.equal(localDashboardOriginAllowed(request, remote), false)
console.log('ok dashboard origin bridge fence')
