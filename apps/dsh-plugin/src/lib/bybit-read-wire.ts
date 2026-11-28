import type { Category } from './bybit-types.js'

export class InvalidBybitReadResponse extends Error {}

export const assetPattern = /^[A-Z0-9]{1,32}$/
export const cursorPattern = /^[A-Za-z0-9%_+=:/.,~-]{1,512}$/
export const orderTypes = ['Market', 'Limit'] as const
export const openStatuses = ['New', 'PartiallyFilled', 'Untriggered', 'Triggered'] as const
export const marginModes = ['REGULAR_MARGIN', 'ISOLATED_MARGIN', 'PORTFOLIO_MARGIN'] as const

export type Product = { category: Category; symbol?: string | undefined }
export type Page = { limit: number; cursor?: string | undefined }
export type ReadRequest = (path: string, query: Record<string, unknown>, signal?: AbortSignal) => Promise<unknown>

export function requireWire(condition: unknown): asserts condition {
  if (!condition) throw new InvalidBybitReadResponse('unexpected Bybit response')
}

export function record(value: unknown): Record<string, unknown> {
  requireWire(typeof value === 'object' && value !== null && !Array.isArray(value))
  return value as Record<string, unknown>
}

export function list(value: unknown, limit: number): unknown[] {
  requireWire(Array.isArray(value) && value.length <= limit)
  return value
}

export function token(value: unknown, pattern = assetPattern): string {
  requireWire(typeof value === 'string' && pattern.test(value))
  return value
}

export function choice<T extends string | number>(value: unknown, choices: readonly T[]): T {
  const found = choices.find((candidate) => candidate === value)
  requireWire(found !== undefined)
  return found
}

export function decimal(value: unknown): string {
  requireWire(typeof value === 'string' && /^-?\d{1,34}(?:\.\d{1,34})?$/.test(value))
  return value
}

export function quantity(value: unknown, allowZero = true): string {
  const amount = decimal(value)
  requireWire(allowZero ? !amount.startsWith('-') : Number(amount) > 0)
  return amount
}

export function optionalDecimal(value: unknown): string | null {
  return value === undefined || value === '' ? null : decimal(value)
}

export function clock(value: unknown): number {
  const time = typeof value === 'string' && /^\d{1,16}$/.test(value) ? Number(value) : value
  requireWire(typeof time === 'number' && Number.isSafeInteger(time) && time > 0)
  return time
}

export function pageCursor(value: unknown): string | null {
  return value === '' ? null : token(value, cursorPattern)
}

export function product(
  value: unknown,
  scope: Product,
  pattern = assetPattern,
): { symbol: string; row: Record<string, unknown> } {
  const row = record(value)
  const symbol = token(row.symbol, pattern)
  requireWire(scope.symbol === undefined || symbol === scope.symbol)
  return { symbol, row }
}

export function productResult(value: unknown, scope: Product, hasSymbol = false) {
  const result = record(value)
  requireWire(result.category === scope.category && (!hasSymbol || result.symbol === scope.symbol))
  return result
}
