import { environmentDirectory } from './environment-storage.js'
import { rm } from 'node:fs/promises'
import { homedir } from 'node:os'
import { join } from 'node:path'
import {
  bybitAccountId,
  bybitSecret,
  exchangeBybitCode,
  listBybitAccounts,
  openBybitAuthorization,
  readBybitAccount,
  refreshBybitToken,
  type AiAccountSummary,
  type OAuthEnvironment,
  type SelectedBybitAccount,
} from './bybit-oauth-protocol.ts'
import { ensureBybitPrivateDirectory } from './bybit-private-json.ts'
import { protectSecretObject, readSecretObject, removeSecretObject, writeSecretObject } from './credential-vault.js'
import type { SecretPurpose } from './credential-envelope.js'

export type { AiAccountSummary, OAuthEnvironment } from './bybit-oauth-protocol.ts'

type OAuthToken = {
  access_token: string
  refresh_token?: string
  expires_in: number
  refresh_token_expires_in?: number
  token_type: string
  created_at: number
  env: OAuthEnvironment
}

function lifetime(value: unknown, fallback: number): number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : fallback
}

type StoredToken = Omit<OAuthToken, 'token_type'>

function isStoredToken(value: Record<string, unknown>, env: OAuthEnvironment): value is StoredToken {
  return (
    value.env === env &&
    bybitSecret(value.access_token, 4096) &&
    typeof value.created_at === 'number' &&
    Number.isFinite(value.created_at) &&
    value.created_at >= 0 &&
    lifetime(value.expires_in, 0) > 0 &&
    (value.refresh_token === undefined
      ? value.refresh_token_expires_in === undefined
      : bybitSecret(value.refresh_token, 4096) && lifetime(value.refresh_token_expires_in, 0) > 0)
  )
}

/** Compatibility CLI for existing deployments that provision their native owner from a file. */
export class BybitOAuth {
  readonly env: OAuthEnvironment
  readonly directory: string
  readonly callbackFile: string
  readonly initFile: string
  readonly tokenFile: string
  readonly credentialsFile: string

  constructor(
    directory = join(process.env.DSH_HOME || join(homedir(), '.dsh'), 'bybit-quant'),
    env: OAuthEnvironment = 'testnet',
  ) {
    if (env !== 'testnet' && env !== 'live') throw new Error('Unsupported Bybit OAuth environment')
    this.env = env
    this.directory = environmentDirectory(directory, env)
    this.callbackFile = join(this.directory, 'oauth-callback.json')
    this.initFile = join(this.directory, 'oauth-init.json')
    this.tokenFile = join(this.directory, 'oauth-token.json')
    this.credentialsFile = join(this.directory, 'credentials.json')
  }

  /** One in-memory attempt. Store a token only after the matching callback and successful exchange. */
  async connect(present: (url: string) => void): Promise<void> {
    await ensureBybitPrivateDirectory(this.directory)
    const attempt = await openBybitAuthorization(this.env, new AbortController().signal)
    try {
      present(attempt.url)
      const result = await exchangeBybitCode(this.env, await attempt.code, attempt.verifier)
      await this.write(this.tokenFile, 'bybit-oauth-token', this.tokenFrom(result))
    } finally {
      attempt.close()
    }
  }

  async start(): Promise<{ authorizeUrl: string; port: number; received: Promise<void> }> {
    await ensureBybitPrivateDirectory(this.directory)
    const callback = await openBybitAuthorization(this.env, new AbortController().signal, async (proof) => {
      if (this.read(this.initFile, 'bybit-oauth-init')?.state !== proof.state)
        throw new Error('Inactive Bybit callback')
      await this.write(this.callbackFile, 'bybit-oauth-callback', {
        code: proof.code,
        state: proof.state,
        code_verifier: proof.verifier,
      })
    })
    try {
      // Preserve the old callback if binding fails before a new attempt can start.
      await this.write(this.initFile, 'bybit-oauth-init', {
        state: callback.state,
        verifier: callback.verifier,
        redirectUri: new URL(callback.url).searchParams.get('redirect_uri'),
        port: callback.port,
      })
      await rm(this.callbackFile, { force: true })
    } catch {
      callback.close()
      throw new Error('Could not prepare the Bybit OAuth callback')
    }
    const received = callback.code.then(() => undefined).finally(callback.close)
    void received.catch(() => undefined)
    return { authorizeUrl: callback.url, port: callback.port, received }
  }

  async exchange(): Promise<void> {
    const callback = this.read(this.callbackFile, 'bybit-oauth-callback')
    const init = this.read(this.initFile, 'bybit-oauth-init')
    if (
      init === undefined ||
      callback === undefined ||
      !bybitSecret(init.state) ||
      !bybitSecret(init.verifier) ||
      !bybitSecret(callback.code, 2048) ||
      callback.state !== init.state ||
      callback.code_verifier !== init.verifier
    ) {
      throw new Error(`OAuth callback validation failed; restart ${this.env} authorization`)
    }
    const result = await exchangeBybitCode(this.env, callback.code, init.verifier)
    await this.write(this.tokenFile, 'bybit-oauth-token', this.tokenFrom(result))
    await rm(this.callbackFile, { force: true })
    await rm(this.initFile, { force: true })
  }

  async accounts(): Promise<AiAccountSummary[]> {
    return await listBybitAccounts(this.env, await this.validToken())
  }

  async selectAccount(subMemberId: string): Promise<void> {
    if (bybitAccountId(subMemberId) === null) throw new Error('sub_member_id must contain 1–24 digits')
    await this.saveAccount(await readBybitAccount(this.env, await this.validToken(), { uid: subMemberId }))
  }

  async createAccount(): Promise<void> {
    const token = await this.validToken()
    if ((await listBybitAccounts(this.env, token)).length >= 5) {
      throw new Error('Bybit permits at most 5 AI sub-accounts; refusing to create another')
    }
    await this.saveAccount(await readBybitAccount(this.env, token, { create: true }))
  }

  private async saveAccount(account: SelectedBybitAccount): Promise<void> {
    const existing = this.read(this.credentialsFile, 'bybit-credentials')
    if (existing?.env !== undefined && existing.env !== this.env) {
      throw new Error('Refusing to replace a Bybit credentials file for a different environment')
    }
    await this.write(this.credentialsFile, 'bybit-credentials', {
      ...existing,
      apiKey: account.apiKey,
      apiSecret: account.apiSecret,
      sub_member_id: account.uid,
      env: this.env,
    })
  }

  private tokenFrom(result: Record<string, unknown>, previous?: StoredToken): OAuthToken {
    if (!bybitSecret(result.access_token, 4096)) {
      throw new Error(`Bybit ${this.env} OAuth did not return an access token`)
    }
    const createdAt = Math.floor(Date.now() / 1000)
    const rotated = bybitSecret(result.refresh_token, 4096) ? result.refresh_token : undefined
    const remaining = previous ? previous.created_at + (previous.refresh_token_expires_in ?? 0) - createdAt : 0
    const refresh = rotated ?? (remaining > 0 ? previous?.refresh_token : undefined)
    const refreshFields =
      refresh !== undefined
        ? {
            refresh_token: refresh,
            refresh_token_expires_in:
              rotated === undefined
                ? remaining
                : lifetime(result.refresh_token_expires_in, lifetime(remaining, 2_592_000)),
          }
        : {}
    return {
      access_token: result.access_token,
      expires_in: lifetime(result.expires_in, previous?.expires_in ?? 86_400),
      token_type: 'bearer',
      created_at: createdAt,
      env: this.env,
      ...refreshFields,
    }
  }

  private async validToken(): Promise<string> {
    const token = this.read(this.tokenFile, 'bybit-oauth-token')
    if (token?.env !== this.env) throw new Error(`No Bybit ${this.env} OAuth authorization; authorize first`)
    if (!isStoredToken(token, this.env)) throw new Error(`Invalid Bybit ${this.env} OAuth token record`)
    const accessLifetime = token.expires_in
    const refreshLifetime = lifetime(token.refresh_token_expires_in, 0)
    const refresh = token.refresh_token
    const age = Math.floor(Date.now() / 1000) - token.created_at
    if (age < accessLifetime - (refresh === undefined ? 0 : 60)) return token.access_token
    if (refresh === undefined) throw new Error(`Bybit ${this.env} OAuth access token expired; authorize again`)
    if (age >= refreshLifetime) {
      throw new Error(`Bybit ${this.env} OAuth refresh token expired; authorize again`)
    }
    const refreshed = this.tokenFrom(await refreshBybitToken(this.env, refresh), token)
    await this.write(this.tokenFile, 'bybit-oauth-token', refreshed)
    return refreshed.access_token
  }

  private read(path: string, purpose: SecretPurpose) {
    const value = readSecretObject(path, { purpose, environment: this.env })
    if (value?.env !== undefined && value.env !== this.env)
      throw new Error(
        purpose === 'bybit-credentials'
          ? 'Refusing to replace a Bybit credentials file for a different environment'
          : 'Standalone OAuth record belongs to a different environment',
      )
    return value
  }

  private async write(path: string, purpose: SecretPurpose, value: Record<string, unknown>) {
    await writeSecretObject(path, value, { purpose, environment: this.env })
  }

  private records(): [string, SecretPurpose][] {
    return [
      [this.initFile, 'bybit-oauth-init'],
      [this.callbackFile, 'bybit-oauth-callback'],
      [this.tokenFile, 'bybit-oauth-token'],
      [this.credentialsFile, 'bybit-credentials'],
    ]
  }

  status(): Record<string, boolean> {
    return Object.fromEntries(
      this.records().map(([path, purpose]) => [purpose, this.read(path, purpose) !== undefined]),
    )
  }

  async clear(): Promise<void> {
    for (const [path, purpose] of this.records()) this.read(path, purpose)
    for (const [path, purpose] of this.records()) await removeSecretObject(path, { purpose, environment: this.env })
  }

  async protect(): Promise<number> {
    const present = this.records().filter(([path, purpose]) => this.read(path, purpose) !== undefined)
    for (const [path, purpose] of present)
      await protectSecretObject(path, { purpose, environment: this.env }, (value) => {
        if (purpose === 'bybit-oauth-token') {
          if (!isStoredToken(value, this.env)) throw new Error('Invalid existing OAuth record; original retained')
          return
        }
        const fields =
          purpose === 'bybit-credentials'
            ? ['apiKey', 'apiSecret']
            : purpose === 'bybit-oauth-init'
              ? ['state', 'verifier']
              : ['state', 'code', 'code_verifier']
        if (
          fields.some((field) => !bybitSecret(value[field], 4096)) ||
          (value.env !== undefined && value.env !== this.env) ||
          (purpose === 'bybit-credentials' && this.env === 'live' && value.env !== this.env)
        )
          throw new Error('Invalid existing OAuth record; original retained')
      })
    return present.length
  }
}

export class BybitTestnetOAuth extends BybitOAuth {
  constructor(directory?: string) {
    super(directory, 'testnet')
  }
}
