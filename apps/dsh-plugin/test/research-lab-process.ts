import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const [origin, dataset, version, training, end, laterDataset, socketPath] = process.argv.slice(2)
assert.ok(
  origin &&
    dataset &&
    version &&
    training &&
    end &&
    laterDataset &&
    socketPath &&
    new URL(origin).hostname === '127.0.0.1',
)
const directory = mkdtempSync(join(tmpdir(), 'bybit-lab-host-'))
const previousHome = process.env.DSH_HOME
const fetcher = globalThis.fetch
const tools = new Map<string, ToolDefinition>()
const disposers: Array<() => void | Promise<void>> = []
let requests = 0

globalThis.fetch = (input, options) => {
  const request = new Request(input, options)
  assert.equal(new URL(request.url).origin, origin)
  assert.ok(
    /^Bearer [\x21-\x7e]{32,128}$/u.test(request.headers.get('authorization') ?? ''),
    'market capability missing',
  )
  assert.ok(['GET', 'POST'].includes(request.method))
  requests++
  return fetcher(request)
}

async function call(name: string, args: Record<string, unknown>) {
  const definition = tools.get(`quant_${name}`)
  assert.ok(definition)
  assert.equal(definition.parameters.additionalProperties, false)
  assert.ok(Array.isArray(definition.output.schema.oneOf))
  const value = await definition.execute(args, { signal: AbortSignal.timeout(19_000) })
  assert.ok(value !== null && typeof value === 'object')
  return value as Record<string, unknown>
}

function report(value: Record<string, unknown>, kind: string) {
  assert.equal(value.ok, true, JSON.stringify(value))
  assert.ok(value.data !== null && typeof value.data === 'object')
  const body = value.data as {
    report_sha256: string
    research_only: boolean
    deployment_eligible: boolean
    summary: Record<string, unknown>
  }
  assert.match(body.report_sha256, /^[a-f0-9]{64}$/)
  assert.equal(body.research_only, true)
  assert.equal(body.deployment_eligible, false)
  assert.equal(body.summary.kind, kind)
  return body
}

try {
  process.env.DSH_HOME = directory
  const context: PluginContext = {
    credentials: {
      resolve() {
        throw new Error('research lab must not resolve a credential')
      },
    },
    tools: {
      register: (definition) => {
        tools.set(definition.name, definition)
      },
    },
    systemPrompt: { section() {} },
    effect(callback) {
      const dispose = callback()
      if (dispose !== undefined) disposers.unshift(dispose)
    },
    inject() {},
  }
  apply(context, {
    env: 'testnet',
    engineBaseUrl: origin,
    engineCapabilitySocket: socketPath,
    stateFile: join(directory, 'state.json'),
    credentialsFile: join(directory, 'unused.json'),
  })
  const scope = { dataset_version: dataset }
  assert.deepEqual(await call('research_factor', { ...scope, factor: 'ROC5', horizon_hours: 0 }), {
    ok: false,
    code: 'invalid_arguments',
  })
  assert.deepEqual(await call('evaluate_model', { ...scope, path: directory }), {
    ok: false,
    code: 'invalid_arguments',
  })
  assert.equal(requests, 0)
  const factor = report(await call('research_factor', { ...scope, factor: 'ROC5', horizon_hours: 4 }), 'factor')
  assert.ok(Array.isArray(factor.summary.windows) && factor.summary.windows.length >= 4)
  const candidate = report(
    await call('generate_strategy_candidate', {
      ...scope,
      factor_report_sha256: factor.report_sha256,
      strategy: { strategy_id: 'sma_cross', version: '0.1.0' },
      expected_relationship: 'negative',
      parameters: [{ name: 'fast', value: 12 }],
    }),
    'strategy_candidate',
  )
  assert.equal(candidate.summary.status, 'awaiting_independent_validation')
  const comparison = { candidate_report_sha256: candidate.report_sha256 }
  assert.deepEqual(await call('evaluate_strategy_candidate', { ...comparison, ...scope }), {
    ok: false,
    code: 'invalid_request',
  })
  const validated = report(
    await call('evaluate_strategy_candidate', { ...comparison, dataset_version: laterDataset }),
    'strategy_candidate_validation',
  )
  assert.equal(validated.summary.candidate_report_sha256, candidate.report_sha256)
  assert.ok(Array.isArray(validated.summary.windows) && validated.summary.windows.length === 5)

  const evaluated = report(
    await call('evaluate_model', {
      ...scope,
      version_sha256: version,
      training_evidence_sha256: training,
      review: { format_version: 1, end_ms: Number(end), forecast_gap_increase_bps: 5, native_gap_increase_bps: 20 },
    }),
    'model_evaluation',
  )
  assert.equal(evaluated.summary.version_sha256, version)
  assert.equal(Object.hasOwn(evaluated.summary, 'predictions'), false)
  for (const body of [factor, candidate, validated, evaluated]) {
    const fetched = await call('get_research_report', { kind: body.summary.kind, report_sha256: body.report_sha256 })
    assert.deepEqual(fetched.data, body)
  }
  const registered = report(
    await call('get_research_report', {
      kind: 'registered_model_evidence',
      report_sha256: training,
    }),
    'registered_model_evidence',
  )
  assert.equal(registered.summary.version_sha256, version)
  assert.equal(Object.hasOwn(registered.summary, 'report_text'), false)
  console.log(
    JSON.stringify({
      ok: true,
      requests,
      dataset,
      factor: factor.report_sha256,
      candidate: candidate.report_sha256,
      validation: validated.report_sha256,
      evaluation: evaluated.report_sha256,
      nativeArtifact: evaluated.summary.native_artifact_sha256,
      state: evaluated.summary.state,
    }),
  )
} finally {
  for (const dispose of disposers) await dispose()
  globalThis.fetch = fetcher
  if (previousHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = previousHome
  rmSync(directory, { recursive: true, force: true })
}
