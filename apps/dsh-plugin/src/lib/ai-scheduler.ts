import { randomUUID } from 'node:crypto'
import {
  configureBackgroundAgent,
  createPluginUserMessage,
  isAgentServices,
  safeSelection,
  type AgentHandle,
  type AgentServices,
} from './ai-agent-services.js'
import type {
  AiLoopLastRun,
  AiLoopSnapshot,
  AiLoopState,
  DecisionReceiptReservation,
  SchedulerOptions,
} from './ai-scheduler-contract.js'
import { clampAiLoopInterval, withDeadline, withinCycleDeadline } from './ai-scheduler-timing.js'
import { acquireAiLoopCheckpoint, type LoopCheckpoint } from './ai-scheduler-checkpoint.js'
import { cycleCompletionReason, createAiLoopCycle } from './ai-scheduler-cycle.js'
import { createAiAgentCleanup } from './ai-agent-cleanup.js'

export type * from './ai-scheduler-contract.js'
export { clampAiLoopInterval } from './ai-scheduler-timing.js'
export { AI_LOOP_TOOL_ALLOWLIST, MAINNET_LOOP_TOOL_ALLOWLIST } from './ai-agent-services.js'
export type { AgentServices } from './ai-agent-services.js'

const MAX_BACKOFF_MS = 60 * 60_000
const MAX_CONSECUTIVE_FAILURES = 3
const DEFAULT_TURN_TIMEOUT_MS = 120_000
const MAX_CLEANUP_TIMEOUT_MS = 60_000
const DEFAULT_CLEANUP_TIMEOUT_MS = 10_000

/**
 * Owns one opt-in, simulated-decision wake-up loop. Each wake-up gets a fresh
 * DSH session so prior market prose cannot grow without bound across cycles.
 * Receipt keys are normalized symbols: one decision per symbol per cycle.
 */
export function createAiScheduler(options: SchedulerOptions) {
  const now = options.now ?? Date.now
  const deadlineNow = options.deadlineNow ?? (() => performance.now())
  const setTimer = options.setTimer ?? setTimeout
  const clearTimer = options.clearTimer ?? clearTimeout
  const turnTimeoutMs =
    options.turnTimeoutMs === 0
      ? 0
      : Math.min(Math.max(Math.trunc(options.turnTimeoutMs ?? DEFAULT_TURN_TIMEOUT_MS), 5_000), 10 * 60_000)
  const cleanupTimeoutMs =
    options.cleanupTimeoutMs === 0
      ? 0
      : Math.min(
          Math.max(Math.trunc(options.cleanupTimeoutMs ?? DEFAULT_CLEANUP_TIMEOUT_MS), 1_000),
          MAX_CLEANUP_TIMEOUT_MS,
        )
  const setTurnTimer = options.setTurnTimer ?? setTimeout
  const clearTurnTimer = options.clearTurnTimer ?? clearTimeout
  const setCleanupTimer = options.setCleanupTimer ?? setTurnTimer
  const clearCleanupTimer = options.clearCleanupTimer ?? clearTurnTimer
  const intervalMs = clampAiLoopInterval(options.intervalMs)
  const environmentAllowed =
    options.environment === 'testnet' ||
    options.environment === 'internal_paper' ||
    (options.environment === 'live' && options.nativeMainnet === true)
  let state: AiLoopState =
    !options.enabled || !options.aiEnabled
      ? 'disabled'
      : !environmentAllowed
        ? 'environment_rejected'
        : 'not_configured'
  let reason = !options.enabled
    ? 'disabled_by_default'
    : !options.aiEnabled
      ? 'ai_track_disabled'
      : !environmentAllowed
        ? 'environment_not_allowed'
        : 'waiting_for_optional_agent_services'
  let services: AgentServices | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let activeHandle: AgentHandle | undefined
  let activeController: AbortController | undefined
  let activeRun: Promise<void> | undefined
  let disposed = false
  let consecutiveFailures = 0
  let nextRunAt: number | null = null
  let lastStartedAt: number | null = null
  let lastCompletedAt: number | null = null
  let lastRun: AiLoopLastRun | null = null
  let activeCycle: ReturnType<typeof createAiLoopCycle> | undefined
  let checkpoint: ReturnType<typeof acquireAiLoopCheckpoint>
  let disposal: Promise<void> | undefined
  let cleanupUncertain = false
  const { cancel, disposeHandle } = createAiAgentCleanup(cleanupTimeoutMs, setCleanupTimer, clearCleanupTimer)

  function clearScheduled(): void {
    if (timer !== undefined) clearTimer(timer)
    timer = undefined
    nextRunAt = null
  }

  function blockForUncertainCleanup(): void {
    cleanupUncertain = true
    if (disposed) return
    state = 'blocked'
    reason = 'agent_cleanup_unconfirmed'
    clearScheduled()
  }

  function recoverAfterLateCreate(delayMs: number): void {
    cleanupUncertain = false
    if (disposed) {
      checkpoint?.close()
      return
    }
    if (consecutiveFailures >= MAX_CONSECUTIVE_FAILURES) {
      state = 'blocked'
      reason = 'three_consecutive_agent_cycle_failures'
      saveCheckpoint(null, null, reason)
      return
    }
    state = 'backoff'
    reason = 'agent_creation_or_turn_failed'
    if (saveCheckpoint(delayMs, null)) schedule(delayMs)
  }

  function snapshot(): AiLoopSnapshot {
    return {
      state,
      enabled: options.enabled,
      environment: options.environment,
      intervalMs,
      consecutiveFailures,
      nextRunAt,
      lastStartedAt,
      lastCompletedAt,
      reason,
      lastRun,
      ...(checkpoint?.current.cycle ? { pendingRecovery: checkpoint.current.cycle.pending } : {}),
    }
  }

  function reserveDecisionReceipt(cycleId: string, decisionKey: string): DecisionReceiptReservation | undefined {
    const cycle = activeCycle
    if (cycle === undefined || cycle.id !== cycleId || cycle.closed || state === 'blocked') return undefined
    return cycle.reserve(decisionKey, {
      canDispatch: () =>
        activeCycle === cycle &&
        !cycle.closed &&
        !disposed &&
        state === 'running' &&
        (cycle.deadlineAt === undefined || deadlineNow() < cycle.deadlineAt),
      checkpoint: () => activeCycle === cycle && saveCheckpoint(null, cycle.recovery()),
      uncertain: () => {
        if (disposed || activeCycle !== cycle) return
        state = 'blocked'
        reason = options.nativeMainnet
          ? 'mainnet_request_uncertain'
          : options.nativeTestnet
            ? 'testnet_request_uncertain'
            : 'paper_outcome_uncertain'
        clearScheduled()
      },
    })
  }

  function saveCheckpoint(delay: number | null, cycle: LoopCheckpoint['cycle'], blockedReason: string | null = null) {
    try {
      checkpoint?.save({
        nextRunAt: delay === null ? null : now() + delay,
        lastStartedAt,
        lastRun,
        consecutiveFailures,
        blockedReason,
        cycle,
      })
      return true
    } catch {
      state = 'blocked'
      reason = 'scheduler_checkpoint_unavailable'
      clearScheduled()
      return false
    }
  }

  function schedule(delayMs: number, recovery = false): void {
    if (
      disposed ||
      state === 'environment_rejected' ||
      (state === 'blocked' && !recovery) ||
      !options.enabled ||
      !options.aiEnabled ||
      services === undefined
    )
      return
    if (timer !== undefined) clearTimer(timer)
    nextRunAt = now() + delayMs
    timer = setTimer(() => {
      timer = undefined
      nextRunAt = null
      if (activeRun !== undefined) return
      const run = tick()
      activeRun = run
      void run.finally(() => {
        if (activeRun === run) activeRun = undefined
      })
    }, delayMs)
  }

  function retryDelay(): number {
    return Math.min(intervalMs * 2 ** Math.max(consecutiveFailures - 1, 0), MAX_BACKOFF_MS)
  }

  async function recoveryReady(): Promise<boolean> {
    if (options.stateFile === undefined) return true
    if (checkpoint === undefined) {
      try {
        checkpoint = acquireAiLoopCheckpoint(options.stateFile, options.environment)
        if (checkpoint !== undefined) options.onOwnershipAcquired?.()
      } catch {
        checkpoint?.close()
        checkpoint = undefined
        state = 'blocked'
        reason = 'scheduler_checkpoint_unavailable'
        return false
      }
      if (checkpoint === undefined) {
        state = 'backoff'
        reason = 'scheduler_owned_by_another_host'
        schedule(5_000)
        return false
      }
      consecutiveFailures = checkpoint.current.consecutiveFailures
      lastStartedAt = checkpoint.current.lastStartedAt
      lastRun = checkpoint.current.lastRun
      lastCompletedAt = lastRun?.completedAt ?? null
    }
    const saved = checkpoint.current
    if (saved.cycle !== null) {
      const pending = await Promise.all(
        saved.cycle.pending.map(async (dispatch) => {
          try {
            return (await options.reconcileDispatch?.(dispatch, AbortSignal.timeout(10_000))) === true
          } catch {
            return false
          }
        }),
      )
      if (disposed) return false
      if (pending.includes(false)) {
        state = 'blocked'
        reason = 'scheduler_dispatch_reconciliation_required'
        schedule(intervalMs, true)
        return false
      }
      if (saved.cycle.pending.some((dispatch) => dispatch.kind === 'mainnet')) {
        consecutiveFailures = 0
        state = 'idle'
        reason = 'mainnet_request_reconciled'
        if (saveCheckpoint(intervalMs, null)) schedule(intervalMs)
        return false
      }
      consecutiveFailures = Math.min(consecutiveFailures + 1, MAX_CONSECUTIVE_FAILURES)
      state = consecutiveFailures >= MAX_CONSECUTIVE_FAILURES ? 'blocked' : 'backoff'
      reason = state === 'blocked' ? 'three_consecutive_agent_cycle_failures' : 'scheduler_interrupted_cycle_recovered'
      const delay = retryDelay()
      if (saveCheckpoint(delay, null, state === 'blocked' ? reason : null)) schedule(delay)
      return false
    }
    if (saved.blockedReason !== null) {
      state = 'blocked'
      reason = saved.blockedReason
      return false
    }
    if (saved.nextRunAt !== null && saved.nextRunAt > now()) {
      state = consecutiveFailures ? 'backoff' : 'idle'
      reason = 'scheduler_waiting_for_checkpoint'
      schedule(Math.min(saved.nextRunAt - now(), 86_400_000))
      return false
    }
    return true
  }

  function configure(value: unknown): void {
    if (disposed || !options.enabled || !environmentAllowed || !options.aiEnabled) return
    if (state === 'blocked') return
    if (!isAgentServices(value) || safeSelection(value) === undefined) {
      services = undefined
      clearScheduled()
      state = 'not_configured'
      reason = !isAgentServices(value) ? 'optional_agent_services_unavailable' : 'default_model_route_unavailable'
      return
    }
    services = value
    if (activeRun !== undefined) return
    state = 'idle'
    reason = 'configured'
    schedule(0)
  }

  async function entryRevision(signal?: AbortSignal): Promise<number | null> {
    try {
      const gate = await options.entryGate?.(signal)
      return gate?.allowed === true && Number.isSafeInteger(gate.revision) && gate.revision >= 0 ? gate.revision : null
    } catch {
      return null
    }
  }

  async function authorizeDecision(cycleId: string, signal?: AbortSignal): Promise<boolean> {
    const cycle = activeCycle
    if (cycle === undefined || cycle.id !== cycleId || cycle.closed || disposed) return false
    if (options.entryGate === undefined) return true
    const revision = await entryRevision(signal)
    if (activeCycle !== cycle || cycle.closed || disposed || signal?.aborted) return false
    // Mainnet reconciliation revisions advance with each signed private-stream
    // observation. The owner validates the proposal's generation/revision at
    // the authenticated request boundary, so a live cycle must remain active
    // while the entry gate stays allowed. Testnet keeps the stricter cycle
    // revision fence because its native tool contract requires it.
    if (options.nativeMainnet && revision !== null) return true
    if (revision !== null && revision === cycle.entryRevision) return true
    cycle.closed = true
    if (state !== 'blocked') {
      state = 'backoff'
      reason = options.nativeMainnet ? 'mainnet_entry_gate_changed' : 'testnet_entry_gate_changed'
    }
    return false
  }

  async function testnetEntryRevision(cycleId: string, signal?: AbortSignal): Promise<number | null> {
    const cycle = activeCycle
    if (!options.nativeTestnet || cycle === undefined || !(await authorizeDecision(cycleId, signal))) return null
    return activeCycle === cycle && !cycle.closed ? cycle.entryRevision : null
  }

  async function tick(): Promise<void> {
    const configured = services
    if (disposed || configured === undefined || activeHandle !== undefined) return
    if (options.stateFile !== undefined && !(await recoveryReady())) return
    if (disposed) return
    const authorizedRevision = options.entryGate === undefined ? null : await entryRevision()
    if (disposed) return
    if (services !== configured) {
      schedule(0)
      return
    }
    if (options.entryGate !== undefined && authorizedRevision === null) {
      state = 'backoff'
      reason = options.nativeMainnet ? 'mainnet_entry_gate_closed' : 'testnet_entry_gate_closed'
      if (saveCheckpoint(intervalMs, null)) schedule(intervalMs)
      return
    }
    const selection = safeSelection(configured)
    if (selection === undefined) {
      state = 'not_configured'
      reason = 'default_model_route_unavailable'
      return
    }

    state = 'starting'
    reason = 'agent_session_starting'
    lastStartedAt = now()
    const cycleDeadlineAt = turnTimeoutMs === 0 ? undefined : deadlineNow() + turnTimeoutMs
    const cycle = createAiLoopCycle((options.createSessionId ?? randomUUID)(), authorizedRevision, now, cycleDeadlineAt)
    if (!saveCheckpoint(null, cycle.recovery())) return
    activeCycle = cycle
    const controller = new AbortController()
    activeController = controller
    let handle: AgentHandle | undefined
    let creationTimedOut = false
    let nextDelay = intervalMs
    try {
      const creation = configured.agents.create({
        sessionId: cycle.id,
        agentOptions: { ...selection, maxTokens: 1600 },
        signal: controller.signal,
        setup(context) {
          configureBackgroundAgent(context, cycle.id, options)
        },
      })
      const created = await withinCycleDeadline(creation, cycleDeadlineAt, deadlineNow, setTurnTimer, clearTurnTimer)
      if (created.timedOut) {
        creationTimedOut = true
        controller.abort()
        blockForUncertainCleanup()
        void creation
          .then(
            async (lateHandle) => {
              if (await disposeHandle(lateHandle, true)) recoverAfterLateCreate(nextDelay)
              else blockForUncertainCleanup()
            },
            () => recoverAfterLateCreate(nextDelay),
          )
          .catch(() => blockForUncertainCleanup())
        throw new Error('agent_creation_timeout')
      }
      handle = created.value
      activeHandle = handle
      if (disposed) return
      if (options.entryGate !== undefined && !(await authorizeDecision(cycle.id, controller.signal))) return
      state = 'running'
      reason = 'agent_turn_in_progress'
      handle.agent.followup(
        createPluginUserMessage(
          options.nativeMainnet
            ? 'Start step 1 of the protected Mainnet proposal cycle with quant_get_mainnet_observation({environment: "mainnet"}), then fetch the reviewed plan before choosing a proposal.'
            : options.nativeTestnet
              ? 'Start step 1 of the native Testnet cycle with quant_get_testnet_observation({}).'
              : 'Start this simulated cycle with quant_brief({}) to discover current candidates.',
        ),
      )
      const turn = await withinCycleDeadline(
        handle.agent.whenIdle(),
        cycleDeadlineAt,
        deadlineNow,
        setTurnTimer,
        clearTurnTimer,
      )
      if (turn.timedOut) {
        cancel(handle)
        throw new Error('agent_turn_timeout')
      }
      if (disposed) return
      consecutiveFailures = 0
      lastCompletedAt = now()
      lastRun = cycle.summarize('completed')
      if (!cycle.closed && snapshot().state !== 'blocked') {
        state = 'idle'
        reason = cycleCompletionReason(options, cycle.decisionCount)
      }
    } catch {
      if (disposed) return
      consecutiveFailures += 1
      lastCompletedAt = now()
      lastRun = cycle.summarize('failed')
      if (cleanupUncertain) {
        state = 'blocked'
        reason = creationTimedOut ? 'agent_creation_timeout_cleanup_pending' : 'agent_cleanup_unconfirmed'
      } else if (consecutiveFailures >= MAX_CONSECUTIVE_FAILURES) {
        state = 'blocked'
        reason = 'three_consecutive_agent_cycle_failures'
      } else {
        state = 'backoff'
        reason = 'agent_creation_or_turn_failed'
        nextDelay = retryDelay()
      }
      try {
        options.onError?.(reason)
      } catch {
        /* reporting must not break scheduler cleanup */
      }
    } finally {
      cycle.closed = true
      if (activeCycle === cycle) activeCycle = undefined
      if (handle !== undefined) {
        const cleaned = await disposeHandle(handle, disposed || creationTimedOut)
        if (!cleaned) blockForUncertainCleanup()
      }
      if (activeHandle === handle) activeHandle = undefined
      if (activeController === controller) activeController = undefined
      if (!disposed && !cleanupUncertain && reason !== 'scheduler_checkpoint_unavailable') {
        const recovery = cycle.recovery()
        if (recovery.pending.length > 0) {
          state = 'blocked'
          reason = 'scheduler_dispatch_reconciliation_required'
          if (saveCheckpoint(null, recovery) && checkpoint !== undefined) schedule(intervalMs, true)
        } else if (saveCheckpoint(nextDelay, null, state === 'blocked' ? reason : null)) schedule(nextDelay)
      }
    }
  }

  function dispose(): Promise<void> {
    if (disposal !== undefined) return disposal
    disposed = true
    state = 'stopping'
    reason = 'plugin_unloading'
    clearScheduled()
    activeController?.abort()
    if (activeHandle !== undefined) cancel(activeHandle)
    disposal = (async () => {
      const shutdown = (async () => {
        await activeRun?.catch(() => undefined)
        const handle = activeHandle
        if (handle === undefined) return
        if (!(await disposeHandle(handle, true))) blockForUncertainCleanup()
        if (activeHandle === handle) activeHandle = undefined
      })()
      const result = await withDeadline(shutdown, cleanupTimeoutMs, setCleanupTimer, clearCleanupTimer)
      if (result.timedOut) {
        cleanupUncertain = true
        try {
          options.onError?.('agent_shutdown_cleanup_unconfirmed')
        } catch {
          /* reporting must not block unload */
        }
      } else if (!cleanupUncertain) checkpoint?.close()
    })()
    return disposal
  }

  return { configure, snapshot, reserveDecisionReceipt, authorizeDecision, testnetEntryRevision, dispose }
}
