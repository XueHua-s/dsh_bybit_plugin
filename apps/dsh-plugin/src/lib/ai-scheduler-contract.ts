export type AiLoopState =
  | 'disabled'
  | 'not_configured'
  | 'environment_rejected'
  | 'starting'
  | 'running'
  | 'idle'
  | 'backoff'
  | 'blocked'
  | 'stopping'
export type AiLoopEnvironment = 'testnet' | 'internal_paper' | 'demo' | 'live'
export type AiLoopDecisionStatus = 'open' | 'flat' | 'rejected' | 'uncertain' | 'queued'
export type AiLoopLastRun = {
  outcome: 'completed' | 'failed'
  decisionsRecorded: number
  latestDecisionId: string | null
  latestDecisionStatus: AiLoopDecisionStatus | null
  completedAt: number
}
export type AiLoopDispatch = {
  kind: 'local' | 'paper' | 'testnet' | 'mainnet'
  requestId: string
  sessionId: string | null
}
export type AiLoopSnapshot = {
  state: AiLoopState
  enabled: boolean
  environment: AiLoopEnvironment
  intervalMs: number
  consecutiveFailures: number
  nextRunAt: number | null
  lastStartedAt: number | null
  lastCompletedAt: number | null
  lastRun: AiLoopLastRun | null
  reason: string
  pendingRecovery?: readonly AiLoopDispatch[]
}
export type DecisionReceipt = {
  commit(
    decisionId: string,
    status: AiLoopDecisionStatus,
  ): { decisionId: string; status: AiLoopDecisionStatus; persistedAt: number }
  release(outcome?: 'refused'): void
}
export type ScheduledDecisionReceipt = DecisionReceipt & {
  beginDispatch(dispatch: AiLoopDispatch, signal?: AbortSignal): boolean
}
export type DecisionReceiptReservation =
  | { kind: 'reserved'; receipt: ScheduledDecisionReceipt }
  | { kind: 'duplicate'; decisionId: string; status: AiLoopDecisionStatus; persistedAt: number }
  | { kind: 'pending' }

type EntryGate = (signal?: AbortSignal) => Promise<{ allowed: boolean; revision: number }>

export type SchedulerOptions = {
  enabled: boolean
  aiEnabled: boolean
  environment: AiLoopEnvironment
  intervalMs: number
  /** Hard wall-clock ceiling for one model turn; zero is only allowed in tests. */
  turnTimeoutMs?: number
  /** Bounded wait for cancellation and handle disposal; zero is only allowed in tests. */
  cleanupTimeoutMs?: number
  /** Monotonic clock used only for the hard cycle deadline. */
  deadlineNow?: () => number
  now?: () => number
  createSessionId?: () => string
  setTimer?: (callback: () => void, delayMs: number) => ReturnType<typeof setTimeout>
  clearTimer?: (timer: ReturnType<typeof setTimeout>) => void
  setTurnTimer?: (callback: () => void, delayMs: number) => ReturnType<typeof setTimeout>
  clearTurnTimer?: (timer: ReturnType<typeof setTimeout>) => void
  setCleanupTimer?: (callback: () => void, delayMs: number) => ReturnType<typeof setTimeout>
  clearCleanupTimer?: (timer: ReturnType<typeof setTimeout>) => void
  onError?: (message: string) => void
  entryGate?: EntryGate
  nativeTestnet?: boolean
  nativeMainnet?: boolean
  stateFile?: string
  onOwnershipAcquired?: () => void
  reconcileDispatch?: (dispatch: AiLoopDispatch, signal: AbortSignal) => Promise<boolean>
}
