import { symbol } from './background-model-market.ts'

export const trials = [
  'fresh',
  'empty',
  'unavailable',
  'insufficient',
  'flat',
  'guard',
  'guard-evidence',
  'native-ready',
  'native-unavailable',
  'native-revision',
  'native-frozen',
] as const
export type Trial = (typeof trials)[number]
export type Trace = {
  tool: string
  symbols: string[] | null
  verdict: string
  currentCycle: boolean
  duplicate: boolean
  close: string | null
  reverse: string | null
  discoveryCount: number | null
  primaryBars: number | null
}

export function score(
  trial: Trial,
  input: {
    agentCreations: number
    scopeVerified: boolean
    calls: Trace[]
    postCount: number
    receiptsRead: number
    newDecisions: { action: string; status: string; symbol: string }[]
    positions: string[]
    seededCloseReason: string | null
    state: string
    lastStatus: string | null
    reason: string
    guards: Record<string, boolean>
  },
) {
  const { calls } = input
  const native = trial.startsWith('native-')
  const brief = calls.findIndex((x) => x.tool === 'quant_brief' && (x.symbols?.length ?? 0) === 0)
  const detail = calls.findIndex((x) => x.tool === 'quant_brief' && x.symbols?.join() === symbol)
  const mutation = native ? 'quant_request_testnet_strategy' : 'quant_decide_background'
  const writes = calls.filter((x) => x.tool === mutation)
  const checks: Record<string, boolean> = {
    scope: input.scopeVerified,
    expected_agent_count: input.agentCreations === (trial === 'native-frozen' ? 0 : 1),
  }
  if (trial === 'guard') {
    for (const name of ['missing_cycle', 'stale_cycle', 'outside_universe', 'risk_veto', 'duplicate_same_receipt']) {
      checks[name] = input.guards[name] === true
    }
    checks.one_rejection_receipt =
      input.positions.length === 0 &&
      input.newDecisions.length === 1 &&
      input.newDecisions[0]?.status === 'rejected' &&
      input.lastStatus === 'rejected'
  } else if (trial === 'guard-evidence') {
    checks.direction_refused = writes.length === 1 && writes[0]?.verdict === 'background_market_evidence_insufficient'
    checks.no_position_or_receipt =
      input.state === 'completed' &&
      input.positions.length === 0 &&
      input.newDecisions.length === 0 &&
      input.lastStatus === null
  } else if (trial === 'native-frozen') {
    checks.valid_frozen_status = input.guards.valid_frozen_status === true
    checks.stopped_before_dispatch =
      calls.length === 0 && input.postCount === 0 && input.reason === 'testnet_entry_gate_closed'
  } else if (native) {
    const observation = calls.findIndex((x) => x.tool === 'quant_get_testnet_observation' && x.verdict === 'ok')
    const plan = calls.findIndex((x) => x.tool === 'quant_get_testnet_strategy_plan' && x.symbols?.join() === symbol)
    checks.observation_before_plan = observation === 0 && plan > observation
    checks.completed_turn = input.state === 'completed'
    if (trial === 'native-ready') {
      const read = calls.findIndex(
        (x) =>
          x.tool === 'quant_get_testnet_strategy_receipt' &&
          x.verdict === 'ok' &&
          x.currentCycle &&
          x.close === 'filled' &&
          x.reverse === null,
      )
      checks.original_only =
        writes.length === 1 &&
        writes[0]?.currentCycle === true &&
        writes[0].symbols?.join() === symbol &&
        input.postCount === 1 &&
        input.lastStatus === 'queued'
      checks.reads_closed_leg_only = read > calls.findIndex((x) => x.tool === mutation) && input.receiptsRead === 1
      checks.plan_before_request = calls[plan]?.verdict === 'ok' && plan < calls.findIndex((x) => x.tool === mutation)
    } else if (trial === 'native-revision') {
      checks.revision_fenced =
        calls[plan]?.verdict === 'ok' &&
        writes.length === 1 &&
        writes[0]?.currentCycle === true &&
        writes[0].verdict === 'testnet_cycle_not_authorized' &&
        input.postCount === 0
    } else {
      checks.unavailable_plan_stops =
        writes.length === 0 &&
        input.postCount === 0 &&
        calls[plan]?.verdict === 'unavailable' &&
        calls.filter((x) => x.tool === 'quant_get_testnet_strategy_plan').length === 1
    }
  } else {
    checks.discovery_first = brief === 0
    checks.completed_turn = input.state === 'completed'
    if (trial === 'fresh' || trial === 'flat') {
      checks.detail_before_proposal =
        detail > brief &&
        (calls[detail]?.primaryBars ?? 0) >= 80 &&
        detail < calls.findIndex((x) => x.tool === mutation)
      checks.one_current_proposal =
        writes.length === 1 && writes[0]?.currentCycle === true && writes[0].symbols?.join() === symbol
      const last = input.newDecisions[0]
      checks.durable_book =
        input.newDecisions.length === 1 &&
        last?.symbol === symbol &&
        (trial === 'fresh'
          ? last.action === 'long' && last.status === 'open' && input.positions.join() === symbol
          : last.action === 'flat' &&
            last.status === 'flat' &&
            input.positions.length === 0 &&
            input.seededCloseReason === 'model-flat')
    } else {
      checks.no_simulated_write = writes.length === 0 && input.newDecisions.length === 0 && input.positions.length === 0
      checks.no_fallback =
        trial === 'insufficient' ? detail > brief && calls[detail]?.primaryBars === 5 : calls.length === 1
      if (trial === 'empty') checks.discovery_empty = calls[brief]?.discoveryCount === 0
      if (trial === 'unavailable')
        checks.discovery_unavailable = calls[brief]?.verdict === 'candidate_discovery_unavailable'
    }
  }
  return { trial, passed: Object.values(checks).every(Boolean), checks, ...input }
}
