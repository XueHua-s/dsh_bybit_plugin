import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createTradingReadClient } from '../dist/index.js'

const [baseUrl, sessionId, cursor] = process.argv.slice(2)
assert.ok(baseUrl && sessionId && cursor)
const capability = readFileSync(0, 'utf8')
const client = createTradingReadClient({
  baseUrl,
  sessionId,
  environment: 'testnet',
  serviceCapability: () => capability,
})
try {
  const account = await client.account()
  assert.ok(account.ok && account.data.scope.source === 'testnet_reconciliation')
  const status = await client.status()
  assert.ok(status.ok && status.data.protected && status.data.generation === 0)
  const positions = await client.positions()
  assert.ok(positions.ok && positions.data.positions.length === 0)
  const orders = await client.orders()
  assert.ok(orders.ok && orders.data.orders.length === 0)
  const page = await client.events({ after: cursor })
  assert.ok(page.ok && page.data.events.length === 1)
  for await (const event of client.subscribe({ after: cursor, signal: AbortSignal.timeout(5000) })) {
    if (event.type === 'status') {
      assert.equal(event.cursor, cursor)
      assert.equal(event.data.environment, 'testnet')
    } else {
      assert.deepEqual(event.data, page.data.events[0])
      break
    }
  }
  console.log('trading_read_process_ok')
} finally {
  client.close()
}
