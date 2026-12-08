import type {
  AiLoopDecisionStatus,
  AiLoopDispatch,
  AiLoopLastRun,
  DecisionReceiptReservation,
  SchedulerOptions,
} from './ai-scheduler-contract.js'

type Committed = { decisionId: string; status: AiLoopDecisionStatus; persistedAt: number }

/** Bounds each turn's writes and retains their original identities until receipt. */
export function createAiLoopCycle(id: string, entryRevision: number | null, now: () => number, deadlineAt?: number) {
  const decisions: Committed[] = []
  const receipts = new Map<string, Committed | null>()
  const pendingDispatches = new Map<string, AiLoopDispatch>()
  return {
    id,
    entryRevision,
    deadlineAt,
    closed: false,
    get decisionCount() {
      return decisions.length
    },
    recovery() {
      return { id, pending: [...pendingDispatches.values()] }
    },
    summarize(outcome: AiLoopLastRun['outcome']): AiLoopLastRun {
      const last = decisions.at(-1)
      return {
        outcome,
        decisionsRecorded: decisions.length,
        latestDecisionId: last?.decisionId ?? null,
        latestDecisionStatus: last?.status ?? null,
        completedAt: now(),
      }
    },
    reserve(
      key: string,
      callbacks: { canDispatch(): boolean; checkpoint(): boolean; uncertain(): void },
    ): DecisionReceiptReservation | undefined {
      const previous = receipts.get(key)
      if (previous === null) return { kind: 'pending' }
      if (previous !== undefined) return { kind: 'duplicate', ...previous }
      if (receipts.size >= 4) return undefined
      receipts.set(key, null)
      let committed: Committed | undefined
      let released = false
      return {
        kind: 'reserved',
        receipt: {
          beginDispatch(dispatch, signal) {
            if (released || committed !== undefined || signal?.aborted || !callbacks.canDispatch()) return false
            if (pendingDispatches.has(key)) return false
            pendingDispatches.set(key, dispatch)
            if (callbacks.checkpoint()) {
              if (!signal?.aborted && callbacks.canDispatch()) return true
              // Storage may have consumed the rest of the turn budget.
              pendingDispatches.delete(key)
              if (!callbacks.checkpoint()) pendingDispatches.set(key, dispatch)
              return false
            }
            pendingDispatches.delete(key)
            return false
          },
          commit(decisionId, status) {
            if (committed !== undefined) return committed
            if (released) throw new Error('decision receipt reservation was released')
            committed = { decisionId, status, persistedAt: now() }
            receipts.set(key, committed)
            decisions.push(committed)
            if (status === 'uncertain') callbacks.uncertain()
            else {
              const dispatch = pendingDispatches.get(key)
              if (dispatch !== undefined && !(dispatch.kind === 'mainnet' && status === 'queued')) {
                pendingDispatches.delete(key)
                if (!callbacks.checkpoint()) pendingDispatches.set(key, dispatch)
              }
            }
            return committed
          },
          release(outcome) {
            if (committed !== undefined || released) return
            released = true
            const dispatch = pendingDispatches.get(key)
            if (dispatch !== undefined && outcome !== 'refused') {
              callbacks.uncertain()
              return
            }
            receipts.delete(key)
            if (dispatch !== undefined) {
              pendingDispatches.delete(key)
              if (!callbacks.checkpoint()) pendingDispatches.set(key, dispatch)
            }
          },
        },
      }
    },
  }
}

export function cycleCompletionReason(
  options: Pick<SchedulerOptions, 'nativeMainnet' | 'nativeTestnet'>,
  decisions: number,
) {
  if (options.nativeMainnet) return decisions ? 'mainnet_request_recorded' : 'mainnet_cycle_without_request'
  if (options.nativeTestnet) return decisions ? 'testnet_request_recorded' : 'testnet_cycle_without_request'
  return decisions
    ? 'agent_turn_completed_with_simulated_decision_receipt'
    : 'agent_turn_completed_without_simulated_decision_receipt'
}
