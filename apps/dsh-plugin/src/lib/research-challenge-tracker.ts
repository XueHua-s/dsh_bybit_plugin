import { record, RESEARCH_ID, type ResearchSnapshot } from './research-team-contract.js'
import type { createResearchStore } from './research-team-store.js'
import {
  challengeDigest,
  challengeOutcome,
  readChallenge,
  readFrozenResearch,
  type ChallengeObservation,
  type ChallengeView,
  type FrozenResearch,
  type ThesisChallenge,
} from './research-thesis-challenge.js'

type Store = ReturnType<typeof createResearchStore>
function plan(terminal: Record<string, unknown>): { frozen: FrozenResearch; challenge: ThesisChallenge } | undefined {
  if (terminal.thesis_challenge === undefined || terminal.frozen_research === undefined) return undefined
  if (terminal.purpose !== 'research_only' || terminal.state !== 'completed') throw new Error('invalid_challenge_plan')
  const frozen = readFrozenResearch(terminal.frozen_research)
  const challenge = readChallenge(terminal.thesis_challenge, frozen)
  if (challengeDigest(terminal.proposal) !== frozen.proposal_sha256) throw new Error('invalid_challenge_plan')
  return { frozen, challenge }
}
function pairedPrice(snapshot: ResearchSnapshot): boolean {
  return (
    snapshot.facts.market?.price === snapshot.referencePrice &&
    snapshot.facts.market.priceObservedAt === snapshot.dataTimestamp
  )
}

function observe(
  frozen: FrozenResearch,
  challenge: ThesisChallenge,
  snapshot: ResearchSnapshot,
  source: string,
  now: number,
): ChallengeObservation | undefined {
  const original = frozen.evidence.snapshot
  if (
    !pairedPrice(original) ||
    !pairedPrice(snapshot) ||
    snapshot.symbol !== original.symbol ||
    snapshot.category !== original.category ||
    snapshot.facts.market?.venue !== original.facts.market?.venue ||
    original.facts.market?.venue !== 'bybit_testnet' ||
    snapshot.dataTimestamp < challenge.criterion.due_at_ms ||
    snapshot.dataTimestamp > challenge.criterion.observe_until_ms ||
    snapshot.dataTimestamp > now ||
    now - snapshot.dataTimestamp >= 300_000 ||
    !Number.isSafeInteger(snapshot.dataTimestamp) ||
    !Number.isFinite(snapshot.referencePrice) ||
    snapshot.referencePrice <= 0 ||
    !RESEARCH_ID.test(source)
  )
    return undefined
  // Eight decimal bps avoids a floating-point boundary misclassifying an exact threshold.
  const price_return_bps = Number(((snapshot.referencePrice / original.referencePrice - 1) * 10000).toFixed(8))
  if (!Number.isFinite(price_return_bps)) return undefined
  return {
    source_job_id: source,
    snapshot_sha256: challengeDigest(snapshot),
    observed_at_ms: snapshot.dataTimestamp,
    reference_price: original.referencePrice,
    observed_price: snapshot.referencePrice,
    price_return_bps,
    cash_return_bps: 0,
    passive_long_gross_return_bps: price_return_bps,
    hypothetical_proposal_gross_return_bps: price_return_bps * frozen.proposal.target_exposure,
    actual_costs_bps: null,
    actual_strategy_net_return_bps: null,
  }
}

/** Public snapshots from normal research supply observations; model output can never resolve a check. */
export function createResearchChallengeTracker(store: Store) {
  async function reconcile(
    snapshot: ResearchSnapshot,
    sourceJobId: string,
    now: number,
    signal: AbortSignal,
  ): Promise<void> {
    for await (const id of store.terminalIds(signal)) {
      if (signal.aborted) return
      if (id === sourceJobId) continue
      try {
        const terminal = store.read(id, 'terminal')
        const bound = terminal === undefined ? undefined : plan(terminal)
        if (bound === undefined || store.read(id, 'challenge-observation') !== undefined) continue
        const observation = observe(bound.frozen, bound.challenge, snapshot, sourceJobId, now)
        if (observation === undefined) continue
        store.append(id, 'challenge-observation', {
          jobId: id,
          plan_record_sha256: terminal?.record_sha256,
          proposal_sha256: bound.frozen.proposal_sha256,
          evidence_sha256: bound.frozen.evidence_sha256,
          snapshot,
          observation,
          outcome: challengeOutcome(bound.challenge, observation.price_return_bps),
          checked_at_ms: now,
        })
      } catch (error: unknown) {
        if (error instanceof Error && 'code' in error && error.code !== 'EEXIST' && error.code !== 'ELOOP')
          throw new Error('challenge_observation_store_unavailable', { cause: error })
        // Corrupt or legacy jobs cannot produce an outcome for another research record.
      }
    }
  }

  function view(id: string, terminal: Record<string, unknown>, now: number): ChallengeView | undefined {
    if (terminal.frozen_research === undefined) return undefined
    const frozen = readFrozenResearch(terminal.frozen_research)
    const { version, frozen_at_ms, proposal_sha256, evidence_sha256, evidence_ids } = frozen
    const base = { frozen: { version, frozen_at_ms, proposal_sha256, evidence_sha256, evidence_ids } }
    if (terminal.thesis_challenge === undefined) return { ...base, challenge: null, outcome: 'unavailable' }
    const bound = plan(terminal)
    if (bound === undefined) throw new Error('invalid_challenge_plan')
    const { challenge } = bound
    if (!pairedPrice(frozen.evidence.snapshot)) return { ...base, challenge, outcome: 'unavailable' }
    try {
      const saved = store.read(id, 'challenge-observation')
      if (saved === undefined)
        return {
          ...base,
          challenge,
          outcome: now > challenge.criterion.observe_until_ms ? 'expired_unknown' : 'pending',
        }
      if (
        saved.plan_record_sha256 !== terminal.record_sha256 ||
        saved.proposal_sha256 !== proposal_sha256 ||
        saved.evidence_sha256 !== evidence_sha256 ||
        typeof saved.checked_at_ms !== 'number' ||
        saved.checked_at_ms > now
      )
        throw new Error('invalid_challenge_observation')
      const source = record(saved.observation)
      const observation = observe(
        frozen,
        challenge,
        record(saved.snapshot) as ResearchSnapshot,
        String(source.source_job_id),
        saved.checked_at_ms,
      )
      if (
        observation === undefined ||
        JSON.stringify(observation) !== JSON.stringify(saved.observation) ||
        saved.outcome !== challengeOutcome(challenge, observation.price_return_bps)
      )
        throw new Error('invalid_challenge_observation')
      return { ...base, challenge, outcome: challengeOutcome(challenge, observation.price_return_bps), observation }
    } catch {
      return { ...base, challenge, outcome: 'unavailable' }
    }
  }
  return { reconcile, view }
}
