import { schema as engine } from './generated/schema.js'
import { schema as paper } from './generated/paper-schema.js'
import { schema as testnet } from './generated/testnet-schema.js'
import { schema as mainnet } from './generated/mainnet-schema.js'
import type { ClientErrorCode } from './transport.js'

type NativeResponse =
  | 'HealthResponse'
  | 'MarketResponse'
  | 'OrderBookResponse'
  | 'LiquidationsResponse'
  | 'RecentTradesResponse'
  | 'VenueEvidenceResponse'
  | 'InstrumentMetadataResponse'
  | 'PaperStatus'
  | 'CommandResponse'
  | 'TestnetStatus'
  | 'TestnetCommand'
  | 'TestnetStrategyPlan'
  | 'TestnetStrategyReceipt'
  | 'MainnetStrategyPlan'
  | 'MainnetStrategyReceipt'

// Exhaustiveness follows the transport type; no new SDK error can silently lack a tool declaration.
const errors = {
  invalid_config: true,
  invalid_symbol: true,
  closed: true,
  cancelled: true,
  timeout: true,
  network_error: true,
  redirect_rejected: true,
  response_too_large: true,
  invalid_response: true,
  not_found: true,
  unavailable: true,
  http_error: true,
  authentication_required: true,
  forbidden: true,
  conflict: true,
  invalid_request: true,
  capability_unavailable: true,
} satisfies Record<ClientErrorCode, true>
export const clientErrorCodes: readonly ClientErrorCode[] = Object.keys(errors) as ClientErrorCode[]

const keywords = ['type', 'const', 'enum', 'required'] as const
const symbolMaps = new Set(['MarketHealth.freshness_seconds', 'MarketHealth.exchange_lag_seconds'])

/** Expand DTO structure into DSH's supported subset; full wire constraints remain enforced by the SDK. */
export function nativeToolSchema(name: NativeResponse): Record<string, unknown> {
  const source = name.startsWith('Testnet')
    ? testnet
    : name.startsWith('Mainnet')
      ? mainnet
      : name === 'PaperStatus' || name === 'CommandResponse'
        ? paper
        : engine
  const definitions: Record<string, unknown> = source.components.schemas
  function resolve(raw: unknown, path: string): Record<string, unknown> {
    if (raw === null || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('invalid_native_tool_schema')
    const shape = raw as Record<string, unknown>
    if (typeof shape.$ref === 'string') {
      const prefix = '#/components/schemas/'
      if (!shape.$ref.startsWith(prefix)) throw new Error('invalid_native_tool_schema_reference')
      const reference = shape.$ref.slice(prefix.length)
      return resolve(definitions[reference], reference)
    }
    const result: Record<string, unknown> = Object.fromEntries(
      keywords.filter((key) => Object.hasOwn(shape, key)).map((key) => [key, shape[key]]),
    )
    if (Array.isArray(shape.anyOf)) return { oneOf: shape.anyOf.map((child) => resolve(child, path)) }
    if (shape.type === 'array') result.items = resolve(shape.items, `${path}[]`)
    if (shape.type === 'object') {
      const properties = shape.properties
      if (
        properties !== undefined &&
        (properties === null || typeof properties !== 'object' || Array.isArray(properties))
      )
        throw new Error('invalid_native_tool_schema_properties')
      result.properties = Object.fromEntries(
        Object.entries(properties ?? {}).map(([key, child]) => [key, resolve(child, `${path}.${key}`)]),
      )
      // DSH supports only boolean additionalProperties. These two SDK-validated
      // symbol dictionaries must retain dynamic keys without changing the DTO.
      if (shape.additionalProperties !== false && !symbolMaps.has(path))
        throw new Error('unsupported_native_tool_dictionary')
      result.additionalProperties = shape.additionalProperties !== false
    }
    if (Object.keys(result).length === 0) throw new Error('unconstrained_native_tool_schema')
    return result
  }
  return resolve(definitions[name], name)
}
