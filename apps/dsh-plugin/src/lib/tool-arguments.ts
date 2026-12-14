import { Ajv, type ValidateFunction } from 'ajv'

const validator = new Ajv({ strict: false, strictNumbers: true, ownProperties: true, logger: false })
const checks = new WeakMap<object, ValidateFunction>()

/** Check the declared tool parameters before I/O. Only plugin-owned schemas are compiled. */
export function validToolArguments(schema: Record<string, unknown>, value: unknown): boolean {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false
  const prototype: unknown = Object.getPrototypeOf(value)
  if (prototype !== Object.prototype && prototype !== null) return false
  let check = checks.get(schema)
  if (check === undefined) {
    check = validator.compile(schema)
    // A removed Cordis scope can release its declarations and compiled validators.
    validator.removeSchema(schema)
    checks.set(schema, check)
  }
  return check(value) === true
}
