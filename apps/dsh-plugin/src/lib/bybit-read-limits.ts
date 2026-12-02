import { createHash } from 'node:crypto'
import { BybitReadRateLimit } from './bybit-error.js'

const originCooldowns = new Map<string, number>()
const minimumCooldownMs = 1_000
const ipBanCooldownMs = 600_000

function headerInteger(value: string | null): number | undefined {
  if (value === null || !/^\d+$/u.test(value)) return undefined
  const parsed = Number(value)
  return Number.isSafeInteger(parsed) ? parsed : undefined
}

function retryAfterMs(value: string | null, wallNow: number): number {
  if (value === null) return 0
  const seconds = headerInteger(value)
  if (seconds !== undefined) {
    const ms = seconds * 1_000
    return Number.isSafeInteger(ms) ? ms : 0
  }
  const at = Date.parse(value)
  return Number.isFinite(at) && new Date(at).toUTCString() === value ? Math.max(0, at - wallNow) : 0
}

function extend(cooldowns: Map<string, number>, key: string, now: number, delayMs: number): void {
  for (const [entry, until] of cooldowns) if (until <= now) cooldowns.delete(entry)
  cooldowns.set(key, Math.max(cooldowns.get(key) ?? 0, now + delayMs))
}

/** Scope Bybit's IP limits across clients and its API limits to the signed route. */
export class BybitReadLimits {
  readonly #routeCooldowns = new Map<string, number>()
  #rateLimitedReads = 0
  #cooldownSuppressedReads = 0

  get metrics() {
    return { rateLimitedReads: this.#rateLimitedReads, cooldownSuppressedReads: this.#cooldownSuppressedReads }
  }

  admit(url: URL, apiKey: string | undefined) {
    const { origin, pathname } = url
    const credential = apiKey === undefined ? 'public' : createHash('sha256').update(apiKey).digest('hex')
    const route = `${origin}${pathname}\n${credential}`
    const remaining = (now: number) =>
      Math.min(
        Number.MAX_SAFE_INTEGER,
        Math.ceil(Math.max(originCooldowns.get(origin) ?? 0, this.#routeCooldowns.get(route) ?? 0) - now),
      )
    const pendingMs = remaining(performance.now())
    if (pendingMs > 0) {
      this.#cooldownSuppressedReads += 1
      throw new BybitReadRateLimit('cooldown', pendingMs, { endpoint: pathname })
    }

    return (
      { status, headers }: Pick<Response, 'status' | 'headers'>,
      { retCode, frequencyBan = false }: { retCode?: number | undefined; frequencyBan?: boolean } = {},
    ): void => {
      const ipBanned = status === 403 && frequencyBan
      const originLimit = ipBanned || status === 429 || retCode === 429
      if (!originLimit && retCode !== 10006) return

      const now = performance.now()
      const wallNow = Date.now()
      const resetAt = retCode === 10006 ? headerInteger(headers.get('X-Bapi-Limit-Reset-Timestamp')) : undefined
      const delay = Math.max(
        ipBanned ? ipBanCooldownMs : minimumCooldownMs,
        retryAfterMs(headers.get('Retry-After'), wallNow),
        (resetAt ?? wallNow) - wallNow,
      )
      const retryInMs = Math.max(delay, remaining(now))
      if (originLimit) extend(originCooldowns, origin, now, delay)
      else extend(this.#routeCooldowns, route, now, delay)
      this.#rateLimitedReads += 1
      throw new BybitReadRateLimit('rate_limited', retryInMs, {
        endpoint: pathname,
        status,
        ...(retCode === undefined ? {} : { retCode }),
      })
    }
  }
}
