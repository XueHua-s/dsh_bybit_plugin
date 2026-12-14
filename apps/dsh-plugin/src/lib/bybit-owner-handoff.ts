import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto'
import { Socket } from 'node:net'
import { join } from 'node:path'

import { BYBIT_OWNER_LINK_CODE } from '../bybit-oauth-panel-contract.js'
import { pinPrivateSocket } from './local-capability.js'
import type { OAuthEnvironment, SelectedBybitAccount } from './bybit-oauth-protocol.js'

const HEX = /^[a-f0-9]{64}$/u
const UID = /^\d{1,24}$/u
const HELLO_LIMIT = 160
const PAYLOAD_LIMIT = 4096
const DEADLINE_MS = 4_000

function matches(received: string, expected: string): boolean {
  return HEX.test(received) && timingSafeEqual(Buffer.from(received, 'ascii'), Buffer.from(expected, 'ascii'))
}

/** Release the selected pair only after the one-use receiver proves the environment, UID and code. */
export async function linkNativeBybitOwner(
  env: OAuthEnvironment,
  code: string,
  account: SelectedBybitAccount,
  parentSignal: AbortSignal,
): Promise<void> {
  const unavailable = () => new Error('native_oauth_handoff_unavailable')
  const root = process.platform === 'darwin' ? '/private/tmp' : process.platform === 'linux' ? '/tmp' : null
  if (root === null || !BYBIT_OWNER_LINK_CODE.test(code)) throw unavailable()
  const separator = code.indexOf('.')
  const path = join(root, `bq-oauth-${code.slice(0, separator)}`, 'owner.sock')
  const key = Buffer.from(code.slice(separator + 1), 'hex')
  const challenge = randomBytes(32).toString('hex')
  const signal = AbortSignal.any([parentSignal, AbortSignal.timeout(DEADLINE_MS)])
  const domain = env === 'live' ? 'bybit-quant-mainnet-owner-v1' : 'bybit-quant-owner-v1'

  const payload = Buffer.from(
    JSON.stringify({
      version: 1,
      environment: env,
      uid: account.uid,
      api_key: account.apiKey,
      api_secret: account.apiSecret,
    }) + '\n',
    'utf8',
  )
  try {
    // The receiver binds both fresh challenges and the independently expected UID into each proof.
    const proof = (tag: 'receiver' | 'transfer' | 'linked', nonce: string, body?: Buffer) => {
      const hmac = createHmac('sha256', key).update(`${domain}\n${tag}\n${challenge}\n${nonce}\n${account.uid}\n`)
      return (body === undefined ? hmac : hmac.update(body)).digest('hex')
    }
    if (payload.length + 65 > PAYLOAD_LIMIT || signal.aborted) throw unavailable()
    const verifySocket = pinPrivateSocket(path)
    await new Promise<void>((accept, reject) => {
      const socket = new Socket({ allowHalfOpen: true })
      let pending = Buffer.alloc(0)
      let acknowledgment: Buffer | undefined
      let finished = false
      const abort = () => finish(false)
      function finish(linked: boolean): void {
        if (finished) return
        finished = true
        signal.removeEventListener('abort', abort)
        socket.destroy()
        if (linked) accept()
        else reject(unavailable())
      }
      signal.addEventListener('abort', abort, { once: true })
      socket.once('error', abort)
      socket.once('close', abort)
      socket.once('connect', () => {
        try {
          verifySocket()
          socket.write(challenge + '\n')
        } catch {
          abort()
        }
      })
      socket.on('data', (chunk: Buffer) => {
        try {
          if (signal.aborted || pending.length + chunk.length > (acknowledgment?.length ?? HELLO_LIMIT)) {
            return abort()
          }
          pending = Buffer.concat([pending, chunk])
          if (acknowledgment !== undefined || pending.filter((byte) => byte === 10).length < 3) return
          const [nonce, uid, signature, end, ...extra] = pending.toString('latin1').split('\n')
          if (
            nonce === undefined ||
            !HEX.test(nonce) ||
            uid === undefined ||
            !UID.test(uid) ||
            uid !== account.uid ||
            signature === undefined ||
            end !== '' ||
            extra.length !== 0 ||
            !matches(signature, proof('receiver', nonce))
          ) {
            return abort()
          }
          verifySocket()
          const wire = Buffer.concat([Buffer.from(proof('transfer', nonce, payload) + '\n', 'ascii'), payload])
          acknowledgment = Buffer.from(proof('linked', nonce) + '\n', 'ascii')
          pending = Buffer.alloc(0)
          socket.end(wire, () => wire.fill(0))
        } catch {
          abort()
        }
      })
      // An authenticated one-shot receiver may unpublish its socket before the final bytes are read.
      socket.once('end', () =>
        finish(!signal.aborted && acknowledgment !== undefined && pending.equals(acknowledgment)),
      )
      try {
        socket.connect(path)
      } catch {
        abort()
      }
    })
  } catch {
    throw unavailable()
  } finally {
    key.fill(0)
    payload.fill(0)
  }
}
