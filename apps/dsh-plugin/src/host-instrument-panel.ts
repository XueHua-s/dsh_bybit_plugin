import { CATALOGUE_PATH, WATCHLIST_PATH, WATCHLIST_SAVE_PATH, instrumentKey } from './instrument-panel-contract.js'
import type { Watchlist } from './instrument-panel-contract.js'
import { createInstrumentCatalogue } from './lib/instrument-catalog.js'
import { panelWatchlist, parseWatchlist } from './lib/panel-watchlist.js'
import type { HostRuntime } from './host-runtime.js'

const headers = { 'cache-control': 'no-store' }
const bodyLimit = 4096

class RejectedRequest extends Error {
  constructor(
    readonly code: string,
    readonly status: number,
  ) {
    super(code)
  }
}

export function registerInstrumentPanel(runtime: HostRuntime): void {
  const { ctx, settings, client, researchMarket } = runtime
  const environment = settings.env
  const dataEnvironment = environment === 'testnet' ? 'testnet' : 'live'
  const catalogue = createInstrumentCatalogue(
    (dataEnvironment === 'testnet' ? researchMarket.client : client).marketReads,
  )
  const preferences = panelWatchlist(`${settings.stateFile}.dashboard-watchlist-${environment}.json`)
  ctx.effect(() => catalogue.close, 'bybit-quant: instrument catalogue shutdown')

  const success = (watchlist: Watchlist) => Response.json({ ok: true, environment, ...watchlist }, { headers })
  const fail = (code: string, status: number) => Response.json({ ok: false, code }, { status, headers })

  async function browse(request: Request): Promise<Response> {
    const query = new URL(request.url).searchParams
    const category = query.get('category')
    const search = (query.get('q') ?? '').trim().toUpperCase()
    const pageText = query.get('page') ?? '0'
    if (
      [...query.keys()].some((key) => !['category', 'q', 'page'].includes(key) || query.getAll(key).length !== 1) ||
      (category !== 'spot' && category !== 'linear') ||
      !/^[A-Z0-9/ -]{0,32}$/u.test(search) ||
      !/^\d{1,3}$/u.test(pageText) ||
      Number(pageText) > 250
    )
      return fail('invalid_arguments', 422)
    try {
      const result = await catalogue.browse(category, search, Number(pageText))
      return Response.json({ ok: true, category, environment, dataEnvironment, ...result }, { headers })
    } catch {
      return fail('catalogue_unavailable', 503)
    }
  }

  function readWatchlist(): Response {
    try {
      return success(preferences.read())
    } catch {
      return fail('watchlist_unavailable', 503)
    }
  }

  async function saveWatchlist(request: Request): Promise<Response> {
    let change: ReturnType<typeof parseWatchlist>
    try {
      change = parseWatchlist(await readChange(request))
    } catch (error: unknown) {
      return error instanceof RejectedRequest ? fail(error.code, error.status) : fail('invalid_arguments', 422)
    }
    if (change.environment !== environment) return fail('watchlist_conflict', 409)
    try {
      const current = preferences.read()
      if (JSON.stringify(current.entries) === JSON.stringify(change.entries)) return success(current)
      if (current.revision !== change.revision) return fail('watchlist_conflict', 409)
      const previouslySaved = new Set(current.entries.map(instrumentKey))
      const added = change.entries.filter((entry) => !previouslySaved.has(instrumentKey(entry)))
      const verified = await Promise.all(
        (['spot', 'linear'] as const).map((category) =>
          catalogue.canWatch(
            category,
            added.filter((entry) => entry.category === category).map((entry) => entry.symbol),
          ),
        ),
      )
      if (verified.includes(false)) return fail('instrument_unavailable', 422)
      request.signal.throwIfAborted()
      const saved = preferences.replace(change.revision, change.entries)
      return saved === null ? fail('watchlist_conflict', 409) : success(saved)
    } catch {
      return fail('watchlist_unavailable', 503)
    }
  }

  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(
      () =>
        web.connection.fetch.register({
          path: CATALOGUE_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          fetch: browse,
        }),
      'bybit-quant: public instrument catalogue',
    )
    web.effect(
      () =>
        web.connection.fetch.register({
          path: WATCHLIST_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          fetch: readWatchlist,
        }),
      'bybit-quant: read display watchlist',
    )
    web.effect(
      () =>
        web.connection.fetch.register({
          path: WATCHLIST_SAVE_PATH,
          methods: ['POST'],
          requestBody: 'streaming',
          fetch: saveWatchlist,
        }),
      'bybit-quant: save display watchlist',
    )
  })
}

async function readChange(request: Request): Promise<unknown> {
  const mediaType = request.headers.get('content-type')?.split(';')[0]?.trim().toLowerCase()
  if (mediaType !== 'application/json') throw new RejectedRequest('unsupported_media_type', 415)
  if (Number(request.headers.get('content-length')) > bodyLimit) throw new RejectedRequest('body_too_large', 413)
  const reader = request.body?.getReader()
  if (reader === undefined) throw new RejectedRequest('invalid_arguments', 422)
  const signal = AbortSignal.any([request.signal, AbortSignal.timeout(5_000)])
  const cancel = () => {
    void reader.cancel().catch(() => undefined)
  }
  signal.addEventListener('abort', cancel, { once: true })
  const body = new Uint8Array(bodyLimit)
  let size = 0
  try {
    signal.throwIfAborted()
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      if (size + value.length > body.length) throw new RejectedRequest('body_too_large', 413)
      body.set(value, size)
      size += value.length
    }
    signal.throwIfAborted()
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(body.subarray(0, size))) as unknown
  } finally {
    signal.removeEventListener('abort', cancel)
    cancel()
    reader.releaseLock()
  }
}
