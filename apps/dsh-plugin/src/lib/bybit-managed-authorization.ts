import {
  bybitAccountId,
  bybitSecret,
  exchangeBybitCode,
  listBybitAccounts,
  openBybitAuthorization,
  readBybitAccount,
  type OAuthEnvironment,
} from './bybit-oauth-protocol.js'

type Notice = { message: string; url?: string }
type AccountPrompt = {
  kind: 'select'
  message: string
  options: readonly { id: string; label: string }[]
  signal?: AbortSignal
}
type Grant = {
  kind: 'grant'
  payload: { version: 1; env: OAuthEnvironment; uid: string; apiKey: string; apiSecret: string }
}
type Interaction = { notify(notice: Notice): void; prompt(prompt: AccountPrompt): Promise<string> }

type Session = Interaction & {
  signal: AbortSignal
  commit(record: Grant): Promise<void>
}

/** Structural subset of the installed DSH services. The Bundle keeps no runtime dependency on DSH packages. */
export type BybitAuthorizationService = {
  registerFlow(flow: {
    key: string
    label: string
    methods: readonly [{ id: string; label: string }]
    run(session: Session): Promise<void>
  }): () => void
  begin(options: {
    key: string
    method: string
    interaction: Interaction
    signal: AbortSignal
  }): Promise<{ status: 'authorized' | 'cancelled' }>
}

export type BybitCredentialRecords = { readRecord?(key: string): Promise<unknown> }

export function bybitAuthorizationKey(env: OAuthEnvironment): string {
  return `bybit-quant/bybit-${env}`
}

function object(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

/** Resolve the complete authorized pair together. An invalid record must not switch accounts by falling back. */
export async function readManagedBybitAccount(
  store: BybitCredentialRecords | undefined,
  env: OAuthEnvironment | 'demo',
) {
  if (env === 'demo' || typeof store?.readRecord !== 'function') return undefined
  const record = await store.readRecord(bybitAuthorizationKey(env))
  if (record === undefined) return undefined
  const grant = object(record)
  const payload = object(grant?.payload)
  const uid = bybitAccountId(payload?.uid)
  if (
    grant?.kind !== 'grant' ||
    payload?.version !== 1 ||
    payload.env !== env ||
    uid === null ||
    !bybitSecret(payload.apiKey) ||
    !bybitSecret(payload.apiSecret)
  ) {
    throw new Error('Invalid DSH-managed Bybit authorization')
  }
  return { uid, apiKey: payload.apiKey, apiSecret: payload.apiSecret }
}

export function registerBybitAuthorization(service: BybitAuthorizationService, env: OAuthEnvironment): () => void {
  return service.registerFlow({
    key: bybitAuthorizationKey(env),
    label: env === 'testnet' ? 'Bybit Testnet AI sub-account' : 'Bybit Mainnet AI sub-account',
    methods: [{ id: 'oauth', label: 'Continue with Bybit' }],
    async run(session) {
      const attempt = await openBybitAuthorization(env, session.signal)
      try {
        session.notify({ message: 'Continue in your browser to authorize Bybit.', url: attempt.url })
        const received = await exchangeBybitCode(env, await attempt.code, attempt.verifier, session.signal)
        const token = received.access_token
        if (!bybitSecret(token, 4096)) throw new Error('Bybit OAuth did not return an access token')
        const accounts = await listBybitAccounts(env, token, session.signal)
        if (accounts.length === 0) throw new Error('No existing Bybit AI sub-account for this environment')
        const uid = await session.prompt({
          kind: 'select',
          message: 'Select an existing Bybit AI sub-account.',
          options: accounts.map((account) => ({
            id: account.sub_member_id,
            label: `${account.nickname} · ${account.sub_member_id}`,
          })),
          signal: session.signal,
        })
        session.signal.throwIfAborted()
        if (!accounts.some((account) => account.sub_member_id === uid)) {
          throw new Error('Select a Bybit account offered by this authorization')
        }
        const account = await readBybitAccount(env, token, { uid }, session.signal)
        await session.commit({ kind: 'grant', payload: { version: 1, env, ...account } })
      } finally {
        attempt.close()
      }
    },
  })
}
