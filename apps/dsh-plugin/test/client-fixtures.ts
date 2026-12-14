import assert from 'node:assert/strict'
import * as React from 'react'

export type TestNode = { type: unknown; props: unknown; children: unknown[] }

export type ReactRuntime = {
  createElement(type: unknown, props: unknown, ...children: unknown[]): TestNode
  useState<T>(initial: T | (() => T)): [T, (next: T | ((previous: T) => T)) => void]
  useEffect(effect: () => void | (() => void), deps?: readonly unknown[]): void
  useMemo<T>(factory: () => T, deps: readonly unknown[]): T
  useCallback<T extends (...args: never[]) => unknown>(fn: T, deps: readonly unknown[]): T
}

export type LoadedBundle = {
  id: string
  factory(require: (specifier: string) => ReactRuntime): Plugin
}

export type Plugin = {
  inject: string[]
  apply(context: PluginContext): void
}

export type Registration = {
  options: Record<string, unknown>
  component: (props: Record<string, unknown>) => TestNode
}

export type PluginContext = {
  effect(factory: () => void | (() => void)): void
  locale: {
    register(namespace: string, dictionaries: { zh: Record<string, string>; en: Record<string, string> }): () => void
    bind(namespace: string): (key: string) => string
  }
  slots: {
    inject(key: string, factory: () => void): void
    register(options: Record<string, unknown>, component: (props: Record<string, unknown>) => TestNode): () => void
  }
}

export type ClientSnapshot = {
  data: Record<string, unknown> | null
  error: string | null
  at: number
}

export function installBundleLoader(onLoad: (bundle: LoadedBundle) => void): void {
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { __ModuleLoader__: { load: onLoad } },
  })
}

export function assertDefined<T>(value: T | undefined, message: string): asserts value is T {
  if (value === undefined) throw new Error(message)
}

type StatusRuntime = Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>
type Cleanup = void | (() => void)
type Effect = { deps: readonly unknown[] | undefined; cleanup: Cleanup }
type RequestRecord = { input: string; init: RequestInit; respond(value: unknown, status?: number): void }

function elements(value: unknown): React.ReactElement<Record<string, unknown>>[] {
  if (Array.isArray(value)) return value.flatMap(elements)
  if (!React.isValidElement<Record<string, unknown>>(value)) return []
  return [value, ...elements(value.props.children)]
}
function text(value: unknown): string {
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  if (Array.isArray(value)) return value.map(text).join('')
  return React.isValidElement<Record<string, unknown>>(value) ? text(value.props.children) : ''
}

/** Runs the real observation effect with stable hook slots and a controlled browser transport. */
export function browserStatusHarness(makeCard: (runtime: StatusRuntime) => () => React.ReactNode, button: string) {
  const states: unknown[] = []
  const effects: Effect[] = []
  const scheduled: Array<() => void> = []
  const requests: RequestRecord[] = []
  let stateIndex = 0
  let effectIndex = 0
  let dirty = true
  let mounted = true
  let writesAfterUnmount = 0
  let tree: unknown
  const runtime: StatusRuntime = {
    createElement: React.createElement,
    useState: (<T>(initial?: T | (() => T)) => {
      const index = stateIndex++
      if (!(index in states)) states[index] = typeof initial === 'function' ? (initial as () => T)() : initial
      return [
        states[index] as T,
        (next: T | ((previous: T) => T)) => {
          if (!mounted) {
            writesAfterUnmount++
            return
          }
          states[index] = typeof next === 'function' ? (next as (previous: T) => T)(states[index] as T) : next
          dirty = true
        },
      ]
    }) as typeof React.useState,
    useEffect: (factory, deps) => {
      const index = effectIndex++
      const previous = effects[index]
      if (
        previous &&
        deps &&
        previous.deps &&
        deps.length === previous.deps.length &&
        deps.every((value, offset) => Object.is(value, previous.deps?.[offset]))
      )
        return
      scheduled.push(() => {
        previous?.cleanup?.()
        effects[index] = { deps, cleanup: factory() }
      })
    },
  }
  const Card = makeCard(runtime)
  function render() {
    while (dirty) {
      dirty = false
      stateIndex = 0
      effectIndex = 0
      tree = Card()
      while (scheduled.length > 0) scheduled.shift()?.()
    }
  }
  globalThis.fetch = (input, init = {}) =>
    new Promise<Response>((resolve) => {
      assert.equal(typeof input, 'string')
      requests.push({
        input: String(input),
        init,
        respond: (value, code = 200) =>
          resolve(
            new Response(JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } }),
          ),
      })
    })
  function check(repeat = false) {
    render()
    const node = elements(tree).find((candidate) => candidate.type === 'button' && text(candidate) === button)
    assert.ok(node, 'read-only status button is present')
    assert.equal(node.props.disabled, false)
    const handler = node.props.onClick as () => void
    handler()
    if (repeat) handler()
    return node
  }
  async function settle() {
    await new Promise<void>((resolve) => setImmediate(resolve))
    render()
  }
  render()
  return {
    requests,
    check,
    settle,
    render,
    inspect: () => {
      render()
      return elements(tree)
    },
    summary: () => {
      render()
      return text(tree)
    },
    unmount() {
      mounted = false
      for (const effect of effects) effect.cleanup?.()
    },
    writesAfterUnmount: () => writesAfterUnmount,
  }
}
