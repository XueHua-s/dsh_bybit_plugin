import assert from 'node:assert/strict'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

/** Recursive check mirroring the harness rule for lossless tool values. */
function assertLossless(value: unknown, path = 'value'): void {
  if (value === null) return
  const type = typeof value
  if (type === 'boolean' || type === 'string') return
  if (type === 'number') {
    assert.ok(Number.isFinite(value), `${path} is not finite: ${value}`)
    assert.ok(!Object.is(value, -0), `${path} is negative zero`)
    return
  }
  assert.equal(type, 'object', `${path} is not JSON (${type})`)
  if (Array.isArray(value)) {
    value.forEach((item, index) => assertLossless(item, `${path}[${index}]`))
    return
  }
  assert.equal(Object.getPrototypeOf(value), Object.prototype, `${path} is not a plain object`)
  assert.ok(value !== undefined && value !== null, `${path} is not an object`)
  for (const [key, member] of Object.entries(value)) assertLossless(member, `${path}.${key}`)
}

export const directory = mkdtempSync(join(tmpdir(), 'bybit-quant-it-'))
export const stateFile = join(directory, 'state.json')
export const tools = new Map()
export const routes = new Map()
export const disposers: Array<() => void> = []
export let sectionText = ''

type TestRoute = { path: string; methods: string[]; fetch(request: Request): Response | Promise<Response> }
type InjectedContext = {
  effect(effect: () => void | (() => void)): void
  webServer: object
  connection: { fetch: { register(route: TestRoute): void | (() => void) } }
}

export const ctx = {
  logger: () => ({ info() {}, warn() {}, error() {} }),
  systemPrompt: {
    section: ({ text }: { text: string }) => {
      sectionText = text
    },
  },
  tools: {
    register: (definition: { name: string }) => {
      tools.set(definition.name, definition)
      return () => {}
    },
  },
  effect: (fn: () => void | (() => void)) => {
    const disposer = fn()
    if (typeof disposer === 'function') disposers.push(disposer)
    return disposer
  },
  inject: (_deps: string[], callback: (context: InjectedContext) => void) =>
    callback({
      effect: (fn: () => void | (() => void)) => {
        const disposer = fn()
        if (typeof disposer === 'function') disposers.push(disposer)
        return disposer
      },
      webServer: {},
      connection: {
        fetch: {
          register: (route: TestRoute) => {
            routes.set(route.path, route)
            return () => routes.delete(route.path)
          },
        },
      },
    }),
}

/** Run one registered tool and assert its value is lossless JSON. */
export async function call(name: string, args: Record<string, unknown>) {
  const definition = tools.get(name)
  assert.ok(definition !== undefined, `tool ${name} is not registered`)
  const value = await definition.execute(args, { signal: undefined })
  assertLossless(value, name)
  return value
}
