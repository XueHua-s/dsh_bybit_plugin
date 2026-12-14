import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import type { ToolDefinition } from '../src/host-runtime.ts'

export const nativeToolNames = [
  'quant_get_testnet_strategy_receipt',
  'quant_get_testnet_strategy_plan',
  'quant_get_testnet_observation',
  'quant_get_engine_status',
  'quant_get_market_snapshot',
  'quant_get_market_orderbook',
  'quant_get_market_liquidations',
  'quant_get_market_trades',
  'quant_get_venue_strategy_evidence',
  'quant_get_instrument_metadata',
  'quant_request_testnet_strategy',
  'quant_get_paper_status',
  'quant_start_paper',
  'quant_stop_paper',
  'quant_submit_paper_order',
  'quant_get_paper_command',
] as const
type Validator = ((value: unknown) => boolean) & { errors?: unknown }
type Compiler = new (options: { strict: boolean }) => { compile(schema: Record<string, unknown>): Validator }
const Ajv = createRequire(new URL('../../../packages/ts/quant-api-client/package.json', import.meta.url))(
  'ajv',
) as Compiler
const compiler = new Ajv({ strict: false })
const validators = new WeakMap<ToolDefinition, Validator>()

export function outputValidator(tool: ToolDefinition): Validator {
  let validator = validators.get(tool)
  if (validator === undefined) {
    assert.ok(Array.isArray(tool.output.schema.oneOf), `${tool.name} needs an explicit result union`)
    validator = compiler.compile(tool.output.schema)
    for (const arbitrary of [{}, { arbitrary: true }, [], null, { ok: true, data: {} }])
      assert.equal(validator(arbitrary), false, `${tool.name} must reject generic fallback objects`)
    validators.set(tool, validator)
  }
  return validator
}

/** Test-only validation at the same registered boundary used by the official pipeline. */
export function assertNativeOutput(tool: ToolDefinition, value: unknown): void {
  if (!(nativeToolNames as readonly string[]).includes(tool.name)) return
  const validator = outputValidator(tool)
  assert.equal(validator(value), true, `${tool.name}: ${JSON.stringify(validator.errors)}`)
  if (value !== null && typeof value === 'object' && !Array.isArray(value))
    assert.equal(validator({ ...value, undeclared: true }), false, `${tool.name}: envelope must stay closed`)
}
