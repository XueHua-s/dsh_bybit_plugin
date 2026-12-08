import { schema } from './generated/schema.js'
import { schema as paperSchema } from './generated/paper-schema.js'
import { schema as testnetSchema } from './generated/testnet-schema.js'
import { schema as mainnetSchema } from './generated/mainnet-schema.js'
import { schema as demoSchema } from './generated/demo-schema.js'
import type { components } from './generated/paths.js'
import { TransportError } from './transport.js'
import { validateResponse } from './validation.js'
import type { ClientFailure, RequestOptions } from './index.js'

export type ResearchResult<T> = { ok: true; status: 200; data: T } | ClientFailure
type ResponseName =
  | 'StrategyCatalog'
  | 'StrategyBacktestReceipt'
  | 'StrategyDetail'
  | 'StrategyStudy'
  | 'LabReport'
  | 'ScheduledResearchReviews'
  | 'StrategyCandidateList'
  | 'InstrumentCatalogPage'
  | 'InstrumentMetadataResponse'
type ResponseFor<K extends ResponseName> = components['schemas'][K]
type HttpResult = { response: Response; data?: unknown }
type RequestName = 'FactorRequest' | 'CandidateRequest' | 'CandidateValidationRequest' | 'ModelEvaluationRequest'

export function signalOptions(options: RequestOptions) {
  return options.signal === undefined ? {} : { signal: options.signal }
}

function statusFailure(status: number): ClientFailure {
  switch (status) {
    case 404:
      return { ok: false, status, code: 'not_found' }
    case 409:
      return { ok: false, status, code: 'conflict' }
    case 413:
    case 422:
      return { ok: false, status, code: 'invalid_request' }
    case 503:
      return { ok: false, status, code: 'unavailable' }
    default:
      return { ok: false, status, code: 'http_error' }
  }
}

export async function researchRequest<K extends ResponseName>(
  name: K,
  send: () => Promise<HttpResult>,
  inScope: (data: ResponseFor<K>) => boolean,
): Promise<ResearchResult<ResponseFor<K>>> {
  try {
    const { response, data } = await send()
    if (response.status !== 200) return statusFailure(response.status)
    if (!validateResponse(name, data) || !inScope(data)) return { ok: false, code: 'invalid_response', status: 200 }
    return { ok: true, status: 200, data }
  } catch (error) {
    return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
  }
}

const inputConstraints = [
  'minimum',
  'maximum',
  'exclusiveMinimum',
  'exclusiveMaximum',
  'multipleOf',
  'minLength',
  'maxLength',
  'pattern',
  'minItems',
  'maxItems',
  'uniqueItems',
]

/** Tool schemas resolve trusted wire references and retain the supported structural vocabulary. */
export function researchSchema(
  name: RequestName | ResponseName | 'RecentTradesResponse' | 'VenueEvidenceResponse',
  input = false,
): Record<string, unknown> {
  return toolSchema(name, schema.components.schemas, input)
}

export function tradingSchema(
  name:
    | 'TradingBook'
    | 'DemoTradingBook'
    | 'DemoOwnerStatus'
    | 'DemoCommand'
    | 'DemoEntryReceipt'
    | 'MainnetTradingBook'
    | 'MainnetOwnerStatus'
    | 'MainnetGranted'
    | 'MainnetStopped'
    | 'MainnetEmergencyStopped'
    | 'MainnetPositionExitApproved'
    | 'PaperStatus'
    | 'TestnetEntryReceipt',
): Record<string, unknown> {
  const source = name.startsWith('Demo')
    ? demoSchema
    : name === 'TestnetEntryReceipt'
      ? testnetSchema
      : name.startsWith('Mainnet')
        ? mainnetSchema
        : paperSchema
  return toolSchema(name, source.components.schemas, false)
}

function toolSchema(name: string, definitions: Record<string, unknown>, input: boolean): Record<string, unknown> {
  function resolve(raw: unknown): Record<string, unknown> {
    if (raw === null || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('invalid_tool_schema')
    const shape = raw as Record<string, unknown>
    if (typeof shape.$ref === 'string') {
      if (!shape.$ref.startsWith('#/components/schemas/')) throw new Error('invalid_tool_schema_reference')
      return resolve(definitions[shape.$ref.slice('#/components/schemas/'.length)])
    }
    if (Array.isArray(shape.anyOf)) return { [input ? 'anyOf' : 'oneOf']: shape.anyOf.map(resolve) }
    const constraints = input
      ? Object.fromEntries(inputConstraints.filter((key) => Object.hasOwn(shape, key)).map((key) => [key, shape[key]]))
      : {}
    if (shape.type === 'object') {
      if (shape.properties === null || typeof shape.properties !== 'object') throw new Error('invalid_tool_schema')
      return {
        type: 'object',
        required: shape.required,
        additionalProperties: false,
        properties: Object.fromEntries(Object.entries(shape.properties).map(([key, value]) => [key, resolve(value)])),
      }
    }
    if (shape.type === 'array') return { type: 'array', items: resolve(shape.items), ...constraints }
    if (!['string', 'boolean', 'number', 'integer', 'null'].includes(String(shape.type)))
      throw new Error('invalid_tool_schema')
    return {
      type: shape.type,
      ...constraints,
      ...(shape.const === undefined ? {} : { const: shape.const }),
      ...(shape.enum === undefined ? {} : { enum: shape.enum }),
    }
  }
  return resolve(definitions[name])
}

export function validLabRequest<K extends RequestName>(name: K, value: unknown): value is components['schemas'][K] {
  return validateResponse(name, value)
}
