/** Bybit failure with bounded response metadata for callers. */
export class BybitError extends Error {
  readonly retCode: number | undefined
  readonly endpoint: string | undefined
  readonly status: number | undefined

  constructor(message: string, detail: { retCode?: number; endpoint?: string; status?: number } = {}) {
    super(message)
    this.name = 'BybitError'
    this.retCode = detail.retCode
    this.endpoint = detail.endpoint
    this.status = detail.status
  }
}

/** Signed transport could not resolve its environment-scoped key pair. */
export class BybitCredentialsUnavailable extends BybitError {}

export class BybitReadRateLimit extends BybitError {
  constructor(
    readonly outcome: 'rate_limited' | 'cooldown',
    readonly retryAfterMs: number,
    detail: { endpoint: string; status?: number; retCode?: number },
  ) {
    super(outcome === 'rate_limited' ? 'Bybit read limit reached' : 'Bybit read cooldown is active', detail)
    this.name = 'BybitReadRateLimit'
  }
}
