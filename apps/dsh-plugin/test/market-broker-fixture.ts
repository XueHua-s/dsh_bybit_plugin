import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { chmodSync, mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:net'
import { join } from 'node:path'

export async function marketBroker(origin: string) {
  const directory = mkdtempSync(join(process.platform === 'darwin' ? '/private/tmp' : '/tmp', 'bqm-test-'))
  const path = join(directory, 'market.sock')
  const capability = randomBytes(48).toString('base64url')
  const frame = { version: 1, environment: 'market', session_id: 'market-observation', origin }
  const server = createServer({ allowHalfOpen: true }, (socket) => {
    let request = ''
    socket.setEncoding('utf8').on('data', (data: string) => {
      request += data
    })
    socket.on('end', () => {
      assert.equal(request, JSON.stringify(frame) + '\n')
      socket.end(JSON.stringify({ ...frame, capability }) + '\n')
    })
  })
  await new Promise<void>((resolve) => server.listen(path, resolve))
  chmodSync(path, 0o600)
  return {
    path,
    authorization: `Bearer ${capability}`,
    async close() {
      await new Promise<void>((resolve) => server.close(() => resolve()))
      rmSync(directory, { recursive: true, force: true })
    },
  }
}
