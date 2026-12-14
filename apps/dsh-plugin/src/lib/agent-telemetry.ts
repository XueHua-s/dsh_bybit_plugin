import { randomUUID } from 'node:crypto'
import { request } from 'node:http'
import type { AiLoopSnapshot, AiLoopState } from './ai-scheduler.js'
import type { ResearchRuntimeStatus } from './research-team.js'

const LOOP_STATES = [
  'disabled',
  'not_configured',
  'environment_rejected',
  'starting',
  'running',
  'idle',
  'backoff',
  'blocked',
  'stopping',
] as const satisfies readonly AiLoopState[]
const RESEARCH_STATES = [
  'disabled',
  'not_configured',
  'environment_rejected',
  'idle',
  'running',
  'blocked',
  'stopping',
] as const satisfies readonly ResearchState[]
const OUTCOMES = ['completed', 'failed', 'unsealed'] as const

type ResearchState = ResearchRuntimeStatus['state'] | 'disabled' | 'environment_rejected'
type Snapshot = {
  background: Pick<AiLoopSnapshot, 'state' | 'consecutiveFailures' | 'lastRun'>
  research: Omit<ResearchRuntimeStatus, 'state'> & { state: ResearchState }
}
type Issue = 'telemetry_export_failed' | 'telemetry_export_recovered'
type Attribute = { key: string; value: { stringValue: string } }

export function agentTelemetryPort(value: unknown): number | undefined {
  if (value === undefined) return undefined
  if (typeof value !== 'number' || !Number.isInteger(value) || value < 1 || value > 65535) {
    throw new Error('telemetryPort must be an integer between 1 and 65535')
  }
  return value
}

const attribute = (key: string, stringValue: string): Attribute => ({ key, value: { stringValue } })

function payload(snapshot: Snapshot, resource: Attribute[]): string {
  const timeUnixNano = String(BigInt(Date.now()) * 1_000_000n)
  const point = (value: number, attributes: Attribute[] = []) => ({ timeUnixNano, asInt: String(value), attributes })
  const gauge = (name: string, dataPoints: ReturnType<typeof point>[], unit = '1') => ({
    name: `bybit_quant.agent.${name}`,
    unit,
    gauge: { dataPoints },
  })
  const active = (states: readonly string[], current: string, field: 'state' | 'outcome') =>
    states.map((state) => point(Number(state === current), [attribute(field, state)]))
  const { background, research } = snapshot
  const metrics = [
    gauge('background.state', active(LOOP_STATES, background.state, 'state')),
    gauge('background.consecutive_failures', [point(background.consecutiveFailures)], '{run}'),
    gauge('research.state', active(RESEARCH_STATES, research.state, 'state')),
    gauge('research.running_roles', [point(research.runningRoles)], '{role}'),
  ]
  if (background.lastRun !== null) {
    metrics.push(gauge('background.last_outcome', active(OUTCOMES.slice(0, 2), background.lastRun.outcome, 'outcome')))
  }
  if (research.lastOutcome !== null) {
    metrics.push(gauge('research.last_outcome', active(OUTCOMES, research.lastOutcome, 'outcome')))
  }
  return JSON.stringify({
    resourceMetrics: [
      {
        resource: { attributes: resource },
        scopeMetrics: [
          {
            scope: { name: 'bybit_quant.dsh' },
            metrics,
          },
        ],
      },
    ],
  })
}

function exportBatch(port: number, body: string): Promise<boolean> {
  return new Promise((resolve) => {
    const connection = request(
      {
        hostname: '127.0.0.1',
        port,
        path: '/v1/metrics',
        method: 'POST',
        agent: false,
        signal: AbortSignal.timeout(1_000),
        headers: { 'content-type': 'application/json', 'content-length': Buffer.byteLength(body) },
      },
      (response) => {
        const success = response.statusCode === 200
        response.destroy()
        resolve(success)
      },
    )
    connection.once('error', () => resolve(false))
    connection.end(body)
  })
}

export function startAgentTelemetry(
  port: number,
  environment: 'demo' | 'testnet' | 'live',
  snapshot: () => Snapshot,
  notice: (event: Issue) => void,
): () => Promise<void> {
  const resource = [
    attribute('service.name', 'bybit-quant-dsh-host'),
    attribute('service.instance.id', randomUUID()),
    attribute('deployment.environment.name', environment === 'live' ? 'mainnet' : environment),
  ]
  let inFlight: Promise<void> | undefined
  let stopped: Promise<void> | undefined
  let lastSuccess: boolean | undefined

  async function emit(): Promise<void> {
    let success = false
    try {
      success = await exportBatch(port, payload(snapshot(), resource))
    } catch {
      /* optional diagnostics */
    }
    try {
      if (!success && lastSuccess !== false) notice('telemetry_export_failed')
      if (success && lastSuccess === false) notice('telemetry_export_recovered')
    } catch {
      /* diagnostics cannot affect Agent lifecycle */
    }
    lastSuccess = success
  }

  function collect(): void {
    if (inFlight !== undefined) return
    inFlight = emit().finally(() => {
      inFlight = undefined
    })
  }

  const timer = setInterval(collect, 5_000)
  timer.unref()
  collect()
  return () => {
    if (stopped === undefined) {
      clearInterval(timer)
      stopped = Promise.resolve(inFlight).then(emit)
    }
    return stopped
  }
}
