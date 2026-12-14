import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { apply } from '../dist/index.js'
import type { PluginContext } from '../src/host-runtime.ts'
import { REPOSITORY_PANEL_PATH, REPOSITORY_READ_HEADER } from '../src/repository-panel-contract.ts'
import { readRepositoryPanelResponse } from '../src/client-repository-response.ts'

type Web = Parameters<Parameters<PluginContext['inject']>[1]>[0]
type Route = Parameters<Web['connection']['fetch']['register']>[0]
const commit = '121265d18d467ac717f7af99cb0d669c15d2e73c'
const source = 'specs/skills/thesis-review/SKILL.md'
const fileUrl = `https://github.com/TauricResearch/TradingAgents/blob/${commit}/${source}`

/** Normal authenticated-bridge registration; the outer DSH session transport is not mocked as an auth test. */
export async function checkRepositoryPanel(): Promise<void> {
  const directory = mkdtempSync(join(tmpdir(), 'bq-reference-http-'))
  const previousFetch = globalThis.fetch
  const disposers: Array<() => void | Promise<void>> = []
  let credentialReads = 0,
    reads = 0
  let mode: 'mismatch' | 'offline' | 'hold' = 'mismatch'
  let arrived: (() => void) | undefined
  globalThis.fetch = async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input)
    assert.equal(url.origin, 'https://raw.githubusercontent.com')
    assert.ok(url.pathname.startsWith(`/TauricResearch/TradingAgents/${commit}/`))
    assert.equal(url.search, '')
    assert.equal(url.hash, '')
    assert.equal(init?.credentials, 'omit')
    assert.equal(init?.redirect, 'error')
    reads++
    if (mode === 'hold')
      return new Promise<Response>((_resolve, reject) => {
        const abort = () => reject(Error('synthetic abort'))
        if (init?.signal?.aborted) abort()
        else init?.signal?.addEventListener('abort', abort, { once: true })
        arrived?.()
      })
    if (mode === 'offline') throw Error('synthetic upstream unavailable')
    return new Response('<script>untrusted fixture</script>', { headers: { 'content-type': 'text/plain' } })
  }
  function mount(extra: Record<string, unknown> = {}) {
    const routes = new Map<string, Route>()
    const ctx: PluginContext = {
      credentials: {
        async resolve() {
          credentialReads++
          throw Error('no account access')
        },
      },
      tools: { register() {} },
      systemPrompt: { section() {} },
      effect(factory) {
        const cleanup = factory()
        if (cleanup) disposers.push(cleanup)
      },
      inject(_dependencies, callback) {
        callback({
          effect(factory) {
            const cleanup = factory()
            if (cleanup) disposers.push(cleanup)
          },
          connection: {
            fetch: {
              register(route) {
                routes.set(route.path, route)
                return () => {
                  routes.delete(route.path)
                }
              },
            },
          },
        })
      },
    }
    apply(ctx, {
      env: 'testnet',
      aiEnabled: true,
      aiBackgroundLoopEnabled: false,
      credentialsFile: join(directory, 'absent.json'),
      stateFile: join(directory, `state-${disposers.length}.json`),
      ...extra,
    })
    const route = routes.get(REPOSITORY_PANEL_PATH)
    assert.ok(route)
    assert.deepEqual(route.methods, ['POST'])
    assert.equal(route.requestBody, 'buffered')
    return { route, routes }
  }
  const request = (body: unknown = { repository: fileUrl }, options: RequestInit = {}, query = '') =>
    new Request(`http://dsh.internal${REPOSITORY_PANEL_PATH}${query}`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', [REPOSITORY_READ_HEADER]: '1', origin: 'http://dsh.internal' },
      body: JSON.stringify(body),
      ...options,
    })
  try {
    const host = mount()
    const originalTaskRoute = host.routes.get('/api/bybit-quant/research-team')
    assert.ok(originalTaskRoute)
    assert.equal(
      (await originalTaskRoute.fetch(new Request('http://dsh.internal/api/bybit-quant/research-team?job=invalid')))
        .status,
      422,
    )
    for (const extra of [{ env: 'live' }, { env: 'demo' }, { aiEnabled: false }]) {
      const response = await mount(extra).route.fetch(request())
      assert.equal(response.status, 403)
    }
    for (const bad of [
      request(undefined, { method: 'GET', body: null }),
      request(undefined, { headers: { 'content-type': 'application/json' } }),
      request(undefined, {
        headers: {
          'content-type': 'application/json',
          [REPOSITORY_READ_HEADER]: '1',
          origin: 'https://foreign.example',
        },
      }),
      request(undefined, {}, '?repository=ignored'),
    ])
      assert.equal((await host.route.fetch(bad)).status, 403)
    for (const body of [
      null,
      [],
      {},
      { repository: fileUrl, extra: true },
      { repository: 2 },
      { repository: fileUrl, path: 2 },
    ])
      assert.equal((await host.route.fetch(request(body))).status, 422)
    assert.equal((await host.route.fetch(request(undefined, { body: 'not JSON' }))).status, 422)
    assert.equal(
      (await host.route.fetch(request(undefined, { body: JSON.stringify({ repository: 'x'.repeat(17000) }) }))).status,
      422,
    )
    assert.equal(reads, 0)
    for (const body of [
      { repository: 'https://unapproved.example/source.py' },
      { repository: fileUrl, path: 'README.md' },
      { repository: fileUrl.replace(commit, 'main') },
    ]) {
      const response = await host.route.fetch(request(body))
      assert.equal(response.status, 200)
      const view = readRepositoryPanelResponse(await response.json())
      assert.ok(view?.ok && !view.receipt.ok)
    }
    assert.equal(reads, 0, 'selection misses do not fetch a substitute')
    for (const repository of [fileUrl, 'https://github.com/TauricResearch/TradingAgents?utm_source=not-reflected']) {
      const response = await host.route.fetch(request({ repository }))
      assert.equal(response.headers.get('cache-control'), 'no-store')
      const raw: unknown = await response.json()
      assert.equal(JSON.stringify(raw).includes('not-reflected'), false)
      const view = readRepositoryPanelResponse(raw)
      assert.ok(view?.ok && view.receipt.ok)
      assert.equal(view.receipt.reference.source.path, source)
      assert.equal(view.receipt.reference.source.verification, 'digest_mismatch')
      assert.equal(view.receipt.reference.source.excerpt, null)
    }
    mode = 'offline'
    const unavailable = readRepositoryPanelResponse(await (await host.route.fetch(request())).json())
    assert.ok(unavailable?.ok && unavailable.receipt.ok)
    assert.equal(unavailable.receipt.reference.source.verification, 'unavailable')
    mode = 'hold'
    const controller = new AbortController()
    const firstRead = new Promise<void>((resolve) => {
      arrived = resolve
    })
    const pending = host.route.fetch(request(undefined, { signal: controller.signal }))
    await firstRead
    assert.equal((await host.route.fetch(request())).status, 409)
    controller.abort()
    assert.equal((await pending).status, 503)
    for (const dispose of disposers.splice(0).toReversed()) await dispose()
    assert.equal((await host.route.fetch(request())).status, 503)
    assert.equal(credentialReads, 0)
    console.log(
      'ok repository HTTP: normal DSH registration, strict/origin/environment/AI fences, fixed source receipts, no substitution, busy/abort/disposal and no account',
    )
  } finally {
    globalThis.fetch = previousFetch
    for (const dispose of disposers.toReversed()) await dispose()
    rmSync(directory, { recursive: true, force: true })
  }
}
if (process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href)
  await checkRepositoryPanel()
