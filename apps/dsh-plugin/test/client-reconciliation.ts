/** Real React reconciler through the shipped Client registration and normal snapshot polling. */
import assert from 'node:assert/strict'
import * as React from 'react'
import { act, create, type ReactTestRenderer, type ReactTestRendererJSON } from 'react-test-renderer'
import {
  assertDefined,
  installBundleLoader,
  type LoadedBundle,
  type Registration,
  type ReactRuntime,
} from './client-fixtures.ts'
import { snapshot } from './render-snapshot.ts'

Object.defineProperty(globalThis, 'IS_REACT_ACT_ENVIRONMENT', { configurable: true, value: true })
let loaded: LoadedBundle | undefined
installBundleLoader((bundle) => {
  loaded = bundle
})
// @ts-expect-error generated bundle has no declarations
await import('../dist/client.js')
assertDefined(loaded, 'bundle registered')
const plugin = loaded.factory((name) => {
  assert.equal(name, 'react')
  return React as unknown as ReactRuntime
})
const registrations: Registration[] = []
plugin.apply({
  effect: (mount) => {
    mount()
  },
  locale: { register: () => () => {}, bind: () => (key) => key },
  slots: {
    inject: (_name, mount) => {
      mount()
    },
    register: (options, component) => {
      registrations.push({ options, component })
      return () => {}
    },
  },
})
const main = registrations.find((entry) => entry.options.name === 'main')
assertDefined(main, 'normal main slot exists')
const Panel = main.component as unknown as React.ComponentType<{ t: (key: string) => string }>
const originalFetch = globalThis.fetch
const originalTimeout = globalThis.setTimeout
const originalClear = globalThis.clearTimeout
const errors: unknown[][] = []
const originalError = console.error
const polls: (() => void)[] = []
let env: 'demo' | 'testnet' | 'live' = 'demo'
let failed = false
let requests = 0
let renderer: ReactTestRenderer | undefined
try {
  console.error = (...args: unknown[]) => {
    errors.push(args)
  }
  globalThis.setTimeout = ((callback: () => void, milliseconds?: number) => {
    if (milliseconds === 5000) {
      polls.push(callback)
      return { poll: true }
    }
    return originalTimeout(callback, milliseconds)
  }) as typeof setTimeout
  globalThis.clearTimeout = ((timer) => {
    if (typeof timer === 'object' && timer !== null && 'poll' in timer) return
    originalClear(timer)
  }) as typeof clearTimeout
  globalThis.fetch = async (input) => {
    assert.ok(String(input).startsWith('/api/bybit-quant'), 'only plugin fixture requests')
    requests++
    if (String(input).includes('symbol='))
      return new Response(JSON.stringify({ ...snapshot(), env, updatedAt: requests }), { status: failed ? 503 : 200 })
    return new Response('{}', { status: 503 })
  }
  await act(async () => {
    renderer = create(React.createElement(Panel, { t: (key) => key }))
  })
  const countHostTitle = (type: string, title: string) => {
    const visit = (node: ReactTestRendererJSON | ReactTestRendererJSON[] | string | null): number => {
      if (node === null || typeof node === 'string') return 0
      if (Array.isArray(node)) return node.reduce((count, child) => count + visit(child), 0)
      return (
        Number(node.type === type && node.children?.includes(title)) +
        (node.children ?? []).reduce((count, child) => count + visit(child), 0)
      )
    }
    return visit(renderer!.toJSON())
  }
  const titles = () => countHostTitle('summary', 'riskTitle')
  assert.equal(titles(), 1)
  for (const next of ['demo', 'demo', 'testnet', 'testnet', 'live', 'live', 'demo'] as const) {
    env = next
    for (failed of [false, true, false]) {
      const poll = polls.shift()
      assertDefined(poll, 'normal poll scheduled')
      await act(async () => {
        poll()
      })
      assert.equal(titles(), 1, `exactly one risk panel after ${env} poll (failure=${failed})`)
      assert.equal(countHostTitle('h2', 'exchangeBookTitle'), 1)
    }
    const refresh = renderer!.root.findAll((node) => node.type === 'button' && node.children.includes('refresh'))[0]
    assertDefined(refresh, 'normal refresh available')
    await act(async () => {
      ;(refresh.props.onClick as () => void)()
    })
    assert.equal(titles(), 1, 'manual refresh also retains one risk panel')
  }
  assert.equal(
    errors.filter((args) => args.some((item) => String(item).includes('same key'))).length,
    0,
    'no duplicate-key warning',
  )
  assert.ok(requests >= 29)
  console.log(
    'ok real React reconciliation: repeated poll, refresh, failure/recovery and Demo/Testnet/Mainnet switches',
  )
} finally {
  if (renderer)
    await act(async () => {
      renderer!.unmount()
    })
  console.error = originalError
  globalThis.fetch = originalFetch
  globalThis.setTimeout = originalTimeout
  globalThis.clearTimeout = originalClear
}
