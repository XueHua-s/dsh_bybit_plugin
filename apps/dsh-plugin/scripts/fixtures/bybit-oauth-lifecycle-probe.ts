/** Synthetic OAuth provider interaction driven through the installed DSH AuthorizationService. */
import { request } from 'node:http'
import { isDeepStrictEqual } from 'node:util'
import type { BybitAuthorizationService } from '../../src/lib/bybit-managed-authorization.js'

export const TESTNET_AUTHORIZATION_KEY = 'bybit-quant/bybit-testnet'

function sendCallback(uri: URL): Promise<void> {
  return new Promise((resolve, reject) => {
    const pending = request(uri, (response) => {
      response.resume()
      response.once('end', () => {
        if (response.statusCode === 200) resolve()
        else reject(new Error('managed OAuth callback rejected'))
      })
    })
    pending.once('error', reject)
    pending.end()
  })
}

export async function probeBybitAuthorization(service: BybitAuthorizationService, parent: AbortSignal): Promise<void> {
  const controller = new AbortController()
  const signal = AbortSignal.any([parent, controller.signal, AbortSignal.timeout(8_000)])
  const previousFetch = globalThis.fetch
  let calls = 0
  let callback: Promise<void> | undefined
  let local = false
  globalThis.fetch = async (input, init) => {
    const url = new URL(String(input))
    if (url.origin !== 'https://api2-testnet.bybit.com') throw new Error('unexpected managed OAuth probe destination')
    calls++
    const tokens =
      url.pathname === '/oauth/v1/public/access_token' &&
      init?.method === 'POST' &&
      new URLSearchParams(String(init.body)).get('code') === 'dsh-managed-code-fixture'
    if (tokens && !local) return Response.json({ retCode: 0, result: { access_token: 'dsh-managed-token-fixture' } })
    if (
      url.pathname !== '/oauth/v1/resource/restrict/ai_accounts' ||
      new Headers(init?.headers).get('authorization') !== 'Bearer dsh-managed-token-fixture'
    ) {
      throw new Error('unexpected managed OAuth probe operation')
    }
    if (url.search === '') {
      return Response.json({ retCode: 0, result: { accounts: [{ sub_member_id: '42', nickname: 'Fixture' }] } })
    }
    if (url.search !== '?sub_member_id=42') throw new Error('the probe selected an unexpected account')
    return Response.json({
      retCode: 0,
      result: {
        sub_member_id: '42',
        api_key: 'dsh-managed-key-fixture',
        api_secret: local ? 'dsh-managed-manual-pair-fixture' : 'dsh-managed-pair-fixture',
      },
    })
  }
  try {
    for (const method of ['oauth', 'oauth_local']) {
      local = method === 'oauth_local'
      calls = 0
      callback = undefined
      let tokenPrompts = 0
      const result = await service.begin({
        key: TESTNET_AUTHORIZATION_KEY,
        method,
        signal,
        interaction: {
          notify(notice) {
            const consent = new URL(notice.url ?? '')
            if (consent.origin !== 'https://testnet.bybit.com')
              throw new Error('unexpected managed OAuth consent origin')
            const target = new URL(consent.searchParams.get('redirect_uri') ?? '')
            if (target.protocol !== 'http:' || target.hostname !== '127.0.0.1' || target.pathname !== '/callback') {
              throw new Error('the managed OAuth callback escaped loopback')
            }
            if (local) return
            target.searchParams.set('state', consent.searchParams.get('state') ?? '')
            target.searchParams.set('code', 'dsh-managed-code-fixture')
            callback = sendCallback(target)
            void callback.catch(() => controller.abort())
          },
          async prompt(prompt) {
            if (prompt.kind === 'secret' && local && !prompt.signal.aborted) {
              tokenPrompts++
              return 'dsh-managed-token-fixture'
            }
            if (prompt.kind !== 'select' || prompt.options[0]?.id !== '42' || prompt.options.length !== 1) {
              throw new Error('the managed OAuth prompt did not match the fixture account')
            }
            return '42'
          },
        },
      })
      await callback
      if (result.status !== 'authorized' || calls !== (local ? 2 : 3) || tokenPrompts !== Number(local)) {
        throw new Error('DSH did not commit the synthetic OAuth attempt')
      }
    }
  } finally {
    globalThis.fetch = previousFetch
    controller.abort()
  }
}

/** Check the installed compatibility tool with the same synthetic OAuth selection. */
export async function probeBybitAccountBoundary(read: () => Promise<unknown>): Promise<void> {
  const previousFetch = globalThis.fetch
  const key = 'dsh-managed-key-fixture'
  const privateValue = 'private-metadata-fixture'
  let calls = 0
  globalThis.fetch = async (input, init) => {
    const url = new URL(String(input))
    if (
      url.href !== 'https://api-testnet.bybit.com/v5/user/query-api' ||
      init?.method !== 'GET' ||
      new Headers(init?.headers).get('X-BAPI-API-KEY') !== key
    )
      throw new Error('Unexpected account boundary probe request')
    calls += 1
    if (calls === 2) return Response.json({ retCode: 10004, retMsg: privateValue })
    return Response.json({
      retCode: 0,
      result: {
        apiKey: key,
        note: privateValue,
        isMaster: false,
        uta: 1,
        readOnly: 1,
        ips: ['*'],
        permissions: { ContractTrade: ['Position', privateValue] },
      },
    })
  }
  try {
    const success = await read()
    if (
      !isDeepStrictEqual(success, {
        view: 'key',
        env: 'testnet',
        isSubAccount: true,
        readOnly: true,
        uta: true,
        ipBinding: 'unbound',
        permissions: { ContractTrade: ['Position'] },
        expiredAt: null,
        deadlineDay: null,
      })
    )
      throw new Error('Installed account tool did not project safe key metadata')
    const denied = await read()
    if (!isDeepStrictEqual(denied, { ok: false, code: 'exchange_error', retCode: 10004 }) || calls !== 2)
      throw new Error('Installed account tool did not return a bounded exchange error')
  } finally {
    globalThis.fetch = previousFetch
  }
}
