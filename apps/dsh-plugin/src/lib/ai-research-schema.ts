/** Complete application contracts, with an explicit projection to DSH's smaller schema vocabulary. */
import { clean } from './host-config.js'
import { validToolArguments } from './tool-arguments.js'

export type Shape = Record<string, unknown>
export const text: Shape = { type: 'string' }
export const number: Shape = { type: 'number' }
export const integer: Shape = { type: 'integer' }
export const boolean: Shape = { type: 'boolean' }
export const nil: Shape = { type: 'null' }
export const literal = (value: string | number | boolean): Shape => ({ type: typeof value, const: value })
export const choices = (values: readonly string[]): Shape => ({ type: 'string', enum: [...values] })
export const object = (properties: Shape, required = Object.keys(properties)): Shape => ({
  type: 'object',
  properties,
  required,
  additionalProperties: false,
})
export const array = (items: Shape): Shape => ({ type: 'array', items })
export const union = (...oneOf: Shape[]): Shape => ({ oneOf })
export const nullable = (shape: Shape): Shape => union(shape, nil)
export const sha256: Shape = { type: 'string', pattern: '^[a-f0-9]{64}$' }
export const timestamp: Shape = { type: 'integer', minimum: 0, maximum: 8.64e15 }
export const id: Shape = {
  type: 'string',
  pattern: '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
}
export const symbol: Shape = { type: 'string', pattern: '^[A-Z0-9]{1,32}$' }
export const category = choices(['linear', 'spot'])
export const invalidArguments = object({ ok: literal(false), code: literal('invalid_arguments') })
export const failure = (codes: readonly string[]): Shape => object({ ok: literal(false), code: choices(codes) })
export const untrustedText = (source?: string): Shape =>
  object({
    kind: literal('untrusted-evidence'),
    source:
      source === undefined
        ? choices(['news', 'social', 'github', 'agent', 'user', 'tool', 'unknown'])
        : literal(source),
    trusted: literal(false),
    text,
  })
export const dictionary = (items: Shape, keyPattern: string): Shape => ({
  type: 'object',
  properties: {},
  additionalProperties: items,
  propertyNames: { pattern: keyPattern },
})

/** Preserve data shape. Typed dictionaries and tuple order are additionally checked in the application. */
export function advertisedOutput(schema: Shape): Shape {
  const result: Shape = {}
  for (const key of ['type', 'const', 'enum', 'required']) if (schema[key] !== undefined) result[key] = schema[key]
  const alternatives = schema.oneOf ?? schema.anyOf
  if (Array.isArray(alternatives)) result.oneOf = alternatives.map((entry: Shape) => advertisedOutput(entry))
  if (schema.type === 'object') {
    result.properties = Object.fromEntries(
      Object.entries((schema.properties ?? {}) as Shape).map(([key, child]) => [key, advertisedOutput(child as Shape)]),
    )
    result.additionalProperties = schema.additionalProperties !== false
    if (typeof schema.description === 'string') result.description = schema.description
    if (typeof schema.additionalProperties === 'object')
      result.description =
        'Dynamic keys are retained; their key/value domain is checked by the application before return.'
  }
  if (schema.type === 'array') {
    result.items = Array.isArray(schema.items)
      ? union(...schema.items.map((entry: Shape) => advertisedOutput(entry)))
      : advertisedOutput(schema.items as Shape)
  }
  return result
}

/** Validate the same JSON projection Host historically renders, without dropping any declared domain field. */
export function checkedOutput(schema: Shape, value: unknown, code: string): unknown {
  const rendered = clean(value)
  if (!validToolArguments(schema, rendered)) throw new Error(code)
  return rendered
}

/** Legacy untrusted extensions are data, not evidence of the current producer. No coercion or lossy JSON. */
export function assertFiniteResearchJson(value: unknown): void {
  const seen = new Set<object>()
  const pending: Array<{ value: unknown; depth: number; exit?: object }> = [{ value, depth: 0 }]
  while (pending.length !== 0) {
    const current = pending.pop()!
    if (current.exit !== undefined) {
      seen.delete(current.exit)
      continue
    }
    if (current.depth > 64) throw new Error('invalid_research_extension')
    const item = current.value
    if (item === null || typeof item === 'string' || typeof item === 'boolean') continue
    if (typeof item === 'number' && Number.isFinite(item) && !Object.is(item, -0)) continue
    if (typeof item !== 'object' || item === null || seen.has(item)) throw new Error('invalid_research_extension')
    seen.add(item)
    pending.push({ value: null, depth: current.depth, exit: item })
    const proto: unknown = Object.getPrototypeOf(item)
    if (Array.isArray(item)) {
      if (proto !== Array.prototype || Reflect.ownKeys(item).length !== item.length + 1)
        throw new Error('invalid_research_extension')
      for (let index = 0; index < item.length; index++) {
        const descriptor = Object.getOwnPropertyDescriptor(item, index)
        if (!descriptor?.enumerable || !Object.hasOwn(descriptor, 'value'))
          throw new Error('invalid_research_extension')
        pending.push({ value: descriptor.value as unknown, depth: current.depth + 1 })
      }
    } else {
      if (proto !== Object.prototype && proto !== null) throw new Error('invalid_research_extension')
      const keys = Reflect.ownKeys(item)
      for (const key of keys) {
        const descriptor = Object.getOwnPropertyDescriptor(item, key)
        if (
          typeof key !== 'string' ||
          key.length > 1024 ||
          !descriptor?.enumerable ||
          !Object.hasOwn(descriptor, 'value')
        )
          throw new Error('invalid_research_extension')
        pending.push({ value: descriptor.value as unknown, depth: current.depth + 1 })
      }
    }
  }
  if (Buffer.byteLength(JSON.stringify(value)) > 192_000) throw new Error('invalid_research_extension')
}
