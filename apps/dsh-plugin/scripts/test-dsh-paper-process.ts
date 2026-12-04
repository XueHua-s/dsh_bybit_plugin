import { existsSync } from 'node:fs'
import { readFile, writeFile } from 'node:fs/promises'
import { setTimeout as delay } from 'node:timers/promises'
import {
  createQuantApiClient,
  type PaperCommand,
  type PaperStatus,
  type PaperSubmitRequest,
} from '@bybit-quant/quant-api-client'
import { createPaperCapabilityProvider } from '../dist/lib/paper-capability.js'
import {
  bounded,
  capabilities,
  captureChildren,
  check,
  clients,
  closeProcessFixture,
  database,
  decode,
  host,
  hostData,
  nativeReaped,
  object,
  origin,
  originalFetch,
  outputIsRedacted,
  providers,
  python,
  pythonFixture,
  sdkData,
  services,
  sessionId,
  socketPath,
  startService,
  terminate,
  VerificationFailure,
  type AiHarness,
  type Host,
} from './fixtures/paper-process-fixture.ts'

let stage = 'temporary_database'
let passed = false
let captureCheckpointFrom: string | undefined
let interruptedCheckpoint: string | undefined
let recoveryPaths: string[] | undefined

async function filled(value: Host, requestId: string, expected: PaperCommand): Promise<PaperCommand> {
  const deadline = performance.now() + 8000
  while (true) {
    const command = hostData<PaperCommand>(await value.call('quant_get_paper_command', { request_id: requestId }))
    check(
      command.command_id === expected.command_id && command.native_client_order_id === expected.native_client_order_id,
      'command_identity_changed',
    )
    if (command.state === 'filled') {
      check(command.cumulative_filled === '0.001', 'native_fill_quantity')
      return command
    }
    check(
      !['rejected', 'risk_rejected', 'reconciliation_required'].includes(command.state) && performance.now() < deadline,
      'native_fill_deadline',
    )
    await delay(30)
  }
}
async function statusUntil(value: Host, expected: PaperStatus['state'], milliseconds = 12000): Promise<PaperStatus> {
  const deadline = performance.now() + milliseconds
  while (true) {
    const result = await value.call('quant_get_paper_status')
    if (result.ok === true) {
      const observed = hostData<PaperStatus>(result)
      if (observed.state === expected) return observed
    }
    check(performance.now() < deadline, `status_${expected}_deadline`)
    await delay(30)
  }
}
const proposal = (request_id: string) => ({
  request_id,
  symbol: 'BTCUSDT',
  side: 'buy',
  quantity: '0.001',
  limit_price: '50000',
})

try {
  check(process.platform === 'darwin' || process.platform === 'linux', 'posix_platform_required')
  check(existsSync(python), 'locked_python_environment_required')
  const migrationHead = pythonFixture([
    '-c',
    'from alembic.script import ScriptDirectory; from quant_data.migrations import migration_config; print(ScriptDirectory.from_config(migration_config()).get_current_head())',
  ]).trim()
  pythonFixture([
    '-c',
    "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('PRAGMA user_version=0'); c.close()",
    database,
  ])
  pythonFixture(['-m', 'quant_data.migrations', database])
  check(
    pythonFixture([
      '-c',
      "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute('select version_num from alembic_version').fetchone()[0]); c.close()",
      database,
    ]).trim() === migrationHead,
    'temporary_schema_required',
  )
  globalThis.fetch = async (input, init) => {
    const request = new Request(input, init)
    const path = new URL(request.url).pathname
    check(new URL(request.url).origin === origin && path.startsWith('/api/v1/trading/'), 'nonpaper_network_forbidden')
    check(
      !request.headers.has('origin') && !request.headers.has('cookie') && !request.headers.has('x-bapi-api-key'),
      'ambient_authority_forbidden',
    )
    recoveryPaths?.push(`${request.method} ${path}`)
    if (request.method === 'POST' && path === '/api/v1/trading/ai-cycles' && captureCheckpointFrom !== undefined) {
      interruptedCheckpoint = await readFile(captureCheckpointFrom, 'utf8')
    }
    return originalFetch(request)
  }
  stage = 'built_host_unix_sdk_cli_start'
  const aiHarness: AiHarness = {} as AiHarness
  const first = await startService({}, aiHarness)
  let status = hostData<PaperStatus>(await first.host.call('quant_get_paper_status'))
  check(status.state === 'idle' && !status.ready && !status.native_process_alive, 'initial_idle_required')
  const startResult = await first.host.call('quant_start_paper')
  if (startResult.ok === true) status = hostData<PaperStatus>(startResult)
  else check(startResult.code === 'outcome_uncertain', 'native_start_failure')
  // An uncertain mutation is recovered by observation only; it is never resent.
  status = await statusUntil(first.host, 'running')
  check(status.ready && status.native_process_alive, 'native_start_required')
  const children = captureChildren(first.service)
  const provider = createPaperCapabilityProvider({ origin, sessionId, socketPath })
  providers.push(provider)
  const privateCapability = async () => {
    const capability = await provider.resolve()
    capabilities.add(capability)
    return capability
  }
  await privateCapability()
  const unauthenticated = await originalFetch(`${origin}/api/v1/trading/status`, { signal: AbortSignal.timeout(1000) })
  check(unauthenticated.status === 401, 'unauthenticated_http_must_fail')
  await unauthenticated.body?.cancel()
  stage = 'stable_ids_idempotency_conflict_native_fills'
  const input = proposal('first-request')
  const receipt = hostData<PaperCommand>(await first.host.call('quant_submit_paper_order', input))
  await filled(first.host, input.request_id, receipt)
  const observed = hostData<PaperStatus>(await first.host.call('quant_get_paper_status'))
  check(
    typeof observed.order_observation_latency_ms === 'number' &&
      Number.isFinite(observed.order_observation_latency_ms) &&
      observed.order_observation_latency_ms > 0,
    'paper_order_observation_latency_required',
  )
  const same = hostData<PaperCommand>(await first.host.call('quant_submit_paper_order', input))
  check(
    same.command_id === receipt.command_id && same.native_client_order_id === receipt.native_client_order_id,
    'duplicate_identity_changed',
  )
  const conflict = await first.host.call('quant_submit_paper_order', { ...input, quantity: '0.002' })
  check(
    conflict.ok === false && conflict.code === 'conflict' && conflict.status === 409,
    'changed_request_must_conflict',
  )
  const later = proposal('later-request')
  const laterReceipt = hostData<PaperCommand>(await first.host.call('quant_submit_paper_order', later))
  check(
    laterReceipt.command_id !== receipt.command_id &&
      laterReceipt.native_client_order_id !== receipt.native_client_order_id,
    'later_command_identity_required',
  )
  await filled(first.host, later.request_id, laterReceipt)
  stage = 'injected_postdispatch_503_original_request_recovery'
  let submitPosts = 0
  let dispatched: PaperCommand | undefined
  const sdk = createQuantApiClient({
    baseUrl: origin,
    timeoutMs: 5000,
    serviceCapability: privateCapability,
    fetch: async (input_, init) => {
      const request = new Request(input_, init)
      const response = await globalThis.fetch(request)
      if (request.method === 'POST') {
        check(new URL(request.url).pathname === '/api/v1/trading/commands', 'fault_probe_submit_only')
        submitPosts++
        check(response.status === 202, 'real_dispatch_202_required_before_injection')
        dispatched = object(await response.json()) as PaperCommand
        check(
          dispatched.session_id === sessionId &&
            typeof dispatched.command_id === 'string' &&
            typeof dispatched.native_client_order_id === 'string',
          'real_dispatch_receipt_required',
        )
        return Response.json({ detail: 'service_unavailable' }, { status: 503 })
      }
      return response
    },
  })
  clients.push(sdk)
  const faultInput: PaperSubmitRequest = {
    ...proposal('postdispatch-request'),
    environment: 'internal_paper',
    session_id: sessionId,
    order_type: 'limit',
    symbol: 'BTCUSDT',
    side: 'buy',
  }
  const uncertain = await sdk.paper.submit(faultInput)
  check(
    !uncertain.ok &&
      uncertain.code === 'outcome_uncertain' &&
      uncertain.cause === 'unavailable' &&
      uncertain.recovery.action === 'query_request' &&
      uncertain.recovery.request_id === faultInput.request_id,
    'postdispatch_503_must_preserve_original_recovery',
  )
  check(dispatched !== undefined && submitPosts === 1, 'exactly_one_actual_submit_required')
  const recovered = sdkData(await sdk.paper.request(faultInput.request_id))
  check(
    recovered.command_id === dispatched.command_id &&
      recovered.native_client_order_id === dispatched.native_client_order_id,
    'postdispatch_recovery_identity_changed',
  )
  await filled(first.host, faultInput.request_id, dispatched)
  check(submitPosts === 1, 'recovery_must_never_resubmit')
  stage = 'real_risk_veto_and_durable_native_evidence'
  const rejected = hostData<PaperCommand>(
    await first.host.call('quant_submit_paper_order', { ...proposal('risk-veto-request'), quantity: '0.1' }),
  )
  check(rejected.state === 'risk_rejected' && rejected.cumulative_filled === '0', 'real_risk_veto_required')
  const proof = object(
    decode(
      pythonFixture([
        '-c',
        `import json,sqlite3,sys
c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True)
queries={'commands':'select count(*) from execution_commands','filled':"select count(*) from execution_commands where state='filled'",'risk_rejected':"select count(*) from execution_commands where state='risk_rejected'",'allowed':'select count(*) from admission_decisions where allowed=1','denied':'select count(*) from admission_decisions where allowed=0','native_filled':"select count(distinct command_id) from paper_native_events where state='filled' and applied=1",'dispatches':"select count(*) from command_events where event_id='internal:dispatch'"}
print(json.dumps({key:c.execute(query).fetchone()[0] for key,query in queries.items()})); c.close()`,
        database,
      ]),
    ),
  )
  check(
    proof.commands === 4 &&
      proof.filled === 3 &&
      proof.risk_rejected === 1 &&
      proof.allowed === 3 &&
      proof.denied === 1 &&
      proof.native_filled === 3 &&
      proof.dispatches === 3,
    'durable_native_risk_evidence_required',
  )
  stage = 'host_ai_internal_paper_cycle_receipt'
  // The scheduler is opt-in and receives a fake Agent only for this process
  // test. The model-facing tools still execute through the real Host and the
  // real Python fixture/cycle service.
  captureCheckpointFrom = `${first.host.stateFile}.ai-loop.internal_paper.json`
  aiHarness.releaseCreation()
  const aiDecision = await bounded(aiHarness.completion, 15_000, 'ai_cycle_completion_deadline')
  captureCheckpointFrom = undefined
  check(
    aiDecision.accepted === true && aiDecision.status === 'open',
    `ai_decision_receipt_status:${JSON.stringify(aiDecision)}`,
  )
  const paperReceipt = object(aiDecision.paperReceipt)
  check(
    paperReceipt.status === 'filled' &&
      typeof paperReceipt.request_id === 'string' &&
      typeof paperReceipt.payload_digest === 'string' &&
      typeof paperReceipt.decision_id === 'string',
    'ai_paper_receipt_required',
  )
  const decisionReceipt = object(aiDecision.decisionReceipt)
  check(
    decisionReceipt.status === 'open' && decisionReceipt.decisionId === paperReceipt.decision_id,
    'ai_scheduler_receipt_binding',
  )
  check(typeof aiHarness.queryCycle === 'function', 'ai_cycle_query_client_required')
  const recoveredCycle = await aiHarness.queryCycle(String(paperReceipt.request_id))
  check(
    recoveredCycle.request_id === paperReceipt.request_id &&
      recoveredCycle.payload_digest === paperReceipt.payload_digest &&
      recoveredCycle.decision_id === paperReceipt.decision_id &&
      recoveredCycle.status === paperReceipt.status,
    'ai_cycle_original_request_recovery',
  )
  stage = 'host_close_independent_service_and_stop_reaping'
  await first.host.close()
  status = sdkData(await sdk.paper.status())
  check(status.state === 'running' && status.native_process_alive, 'host_close_must_preserve_service_and_native')
  stage = 'interrupted_scheduler_reconciles_original_native_receipt'
  check(interruptedCheckpoint !== undefined, 'durable_pre_dispatch_checkpoint_required')
  const restartState = `${first.host.stateFile}.restart`
  const restartCheckpoint = `${restartState}.ai-loop.internal_paper.json`
  await writeFile(restartCheckpoint, interruptedCheckpoint, { mode: 0o600 })
  recoveryPaths = []
  const recoveryHarness = {} as AiHarness
  const recoveryHost = host({ stateFile: restartState }, recoveryHarness)
  try {
    const deadline = performance.now() + 8_000
    while (true) {
      const checkpoint = object(decode(await readFile(restartCheckpoint, 'utf8')))
      if (checkpoint.cycle === null) {
        check(checkpoint.consecutiveFailures === 1, 'interrupted_cycle_failure_budget_required')
        break
      }
      check(performance.now() < deadline, 'scheduler_recovery_deadline')
      await delay(25)
    }
    check(recoveryHarness.creations() === 0, 'recovery_must_not_create_an_agent_before_backoff')
    check(
      recoveryPaths.length === 1 &&
        decodeURIComponent(recoveryPaths[0] ?? '') ===
          `GET /api/v1/trading/ai-cycles/by-request/${paperReceipt.request_id}`,
      'recovery_must_only_read_the_original_request',
    )
  } finally {
    await recoveryHost.close()
    recoveryPaths = undefined
  }
  stage = 'native_stop_reaping'
  const reopenedHost = host()
  const stopResult = await reopenedHost.call('quant_stop_paper')
  if (stopResult.ok === true) status = hostData<PaperStatus>(stopResult)
  else check(stopResult.code === 'outcome_uncertain', 'native_stop_failure')
  status = await statusUntil(reopenedHost, 'stopped')
  check(status.state === 'stopped' && !status.ready && !status.native_process_alive, 'explicit_native_stop_required')
  nativeReaped(first.service)
  await reopenedHost.close()
  sdk.close()
  provider.close()
  stage = 'sigterm_listeners_and_tracker_cleanup'
  await terminate(first.service)
  stage = 'protected_restart_no_replay_or_autostart'
  const restarted = await startService()
  status = hostData<PaperStatus>(await restarted.host.call('quant_get_paper_status'))
  check(status.state === 'protected' && !status.ready && !status.native_process_alive, 'restart_must_be_protected')
  check(status.order_observation_latency_ms === null, 'restart_must_reset_worker_latency')
  const refused = await restarted.host.call('quant_start_paper')
  check(
    refused.ok === false && refused.code === 'outcome_uncertain' && refused.cause === 'unavailable',
    'protected_restart_start_must_refuse',
  )
  status = await statusUntil(restarted.host, 'protected')
  check(!status.native_process_alive, 'protected_restart_native_absent')
  const persisted = hostData<PaperCommand>(
    await restarted.host.call('quant_get_paper_command', { request_id: input.request_id }),
  )
  check(
    persisted.command_id === receipt.command_id &&
      persisted.native_client_order_id === receipt.native_client_order_id &&
      persisted.state === 'filled',
    'restart_durable_identity_required',
  )
  await restarted.host.close()
  await terminate(restarted.service)
  check(outputIsRedacted(), 'captured_capability_disclosure')
  console.log(
    JSON.stringify({
      result: 'ok',
      environment: 'internal_paper',
      synthetic: true,
      commands: 4,
      native_filled: 3,
      risk_rejected: 1,
      injected_postdispatch_503: true,
      actual_fault_submit_posts: submitPosts,
      service_pids: services.map((service) => service.child.pid),
      native_pids: children.filter((item) => item.role === 'native').map((item) => item.pid),
      tracker_pids: children.filter((item) => item.role === 'tracker').map((item) => item.pid),
      host_close_survived: true,
      scheduler_recovery_read_only: true,
      native_reaped: true,
      listeners_closed: true,
      restart: 'protected',
      capability_disclosed: false,
    }),
  )
  passed = true
} catch (error: unknown) {
  console.error(
    `not ok dsh paper process: ${stage}/${error instanceof VerificationFailure ? error.message : 'unexpected_failure'}`,
  )
  process.exitCode = 1
} finally {
  await closeProcessFixture(passed)
}
