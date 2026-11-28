import type { PaperAiCycleReceipt, PaperAiCycleRequest } from '@bybit-quant/quant-api-client'
import { setTimeout as delay } from 'node:timers/promises'
import type { HostRuntime } from './host-runtime.js'
import { createPaperDecisionRequest, paperUniverse, selectPaperCandidate } from './lib/paper-ai-cycle.js'

const pendingPaperStatuses = new Set(['admitted', 'accepted', 'partially_filled', 'claimed', 'selected'])

export async function buildInternalPaperBrief(
  { getPaperFixture, paper }: Pick<HostRuntime, 'getPaperFixture' | 'paper'>,
  symbols: unknown,
  signal?: AbortSignal,
) {
  const fixture = await getPaperFixture(signal).catch(() => undefined)
  if (fixture === undefined) return { ok: false, code: 'paper_fixture_unavailable', next: 'End without a proposal.' }
  if (symbols !== undefined && (!Array.isArray(symbols) || symbols.length > 4))
    throw new Error('select up to four symbols from the current paper fixture universe')
  const universe = paperUniverse(fixture)
  const selected = symbols?.map((symbol: unknown) => selectPaperCandidate(fixture, symbol)) ?? []
  const risk = selected.length === 0 ? undefined : await paper.risk(signal)
  if (risk !== undefined && (!risk.ok || risk.data.protected || risk.data.exposure?.equity_usdt == null))
    return { ok: false, code: 'paper_risk_unavailable', next: 'End without a proposal.' }
  return {
    next:
      selected.length === 0
        ? 'Select eligible fixture symbols and call quant_brief again with those symbols.'
        : 'Use the selected fixture evidence to choose a signed exposure fraction or end without a proposal.',
    brief: null,
    candidateUniverse: {
      ...universe,
      candidates: universe.candidates.map(({ symbol, bid, ask }) => ({ symbol, bid, ask })),
    },
    selectedSymbols: selected.map(({ symbol }) => symbol),
    ...(risk?.ok ? { account: { equity_usdt: risk.data.exposure?.equity_usdt, limits: risk.data.limits } } : {}),
    selectedCandidates: selected.map(({ bars, selector_evidence, ...candidate }) => ({
      ...candidate,
      candleCount: bars.length,
      firstClose: bars[0]?.close,
      recentCloses: bars.slice(-8).map(({ close }) => close),
      selector_evidence: selector_evidence.map(
        ({ strategy_id, version, evidence_digest, ready_signal, current_status, validation_status }) => ({
          strategy_id,
          version,
          evidence_digest,
          ready_signal,
          current_status,
          validation_status,
        }),
      ),
    })),
  }
}

export async function runInternalPaperDecision(
  {
    aiScheduler,
    getPaperFixture,
    paper,
    settings,
  }: Pick<HostRuntime, 'aiScheduler' | 'getPaperFixture' | 'paper' | 'settings'>,
  args: Record<string, unknown>,
  exec: { signal?: AbortSignal },
  cycleId: string,
): Promise<unknown> {
  const reservation = aiScheduler.reserveDecisionReceipt(
    cycleId,
    typeof args.symbol === 'string' ? args.symbol.trim().toUpperCase() : '',
  )
  if (reservation === undefined) throw new Error('background decision cycle is stale or its receipt limit is reached')
  if (reservation.kind === 'pending')
    throw new Error('a decision for this symbol is already being submitted in this background cycle')
  if (reservation.kind === 'duplicate') {
    return {
      accepted: reservation.status === 'open' || reservation.status === 'flat',
      status: reservation.status,
      duplicate: true,
      decisionReceipt: {
        cycleId,
        decisionId: reservation.decisionId,
        status: reservation.status,
        persistedAt: reservation.persistedAt,
      },
    }
  }
  let request: PaperAiCycleRequest | undefined
  let dispatchStarted = false
  const recordUncertainOutcome = (original: PaperAiCycleRequest) => {
    const committed = reservation.receipt.commit(original.decision.decision_id, 'uncertain')
    return {
      accepted: false,
      status: 'uncertain',
      decision: {
        id: original.decision.decision_id,
        symbol: original.decision.symbol,
        action: original.decision.action,
        targetExposure: original.decision.target_exposure,
      },
      decisionReceipt: { cycleId, ...committed },
      recovery: { action: 'query_request', request_id: original.request_id },
      note: 'The original Python paper-cycle outcome could not be reconciled. The background loop is blocked; do not create a replacement request.',
    }
  }
  try {
    const fixture = await getPaperFixture(exec.signal)
    const action = args.action
    if (action !== 'long' && action !== 'short' && action !== 'flat')
      throw new Error('internal paper action must be long, short, or flat')
    const strategyId = args.strategyId
    const strategyVersion = args.strategyVersion
    const evidenceDigest = args.evidenceDigest
    const targetExposure = args.targetExposure
    if (typeof targetExposure !== 'number') throw new Error('targetExposure is required for internal paper decisions')
    request = createPaperDecisionRequest({
      sessionId: settings.paperSessionId,
      fixture,
      cycleId,
      symbol: typeof args.symbol === 'string' ? args.symbol : '',
      action,
      targetExposure,
      strategyId: typeof strategyId === 'string' ? strategyId : '',
      strategyVersion: typeof strategyVersion === 'string' ? strategyVersion : '',
      evidenceDigest: typeof evidenceDigest === 'string' ? evidenceDigest : '',
    })
    if (
      !reservation.receipt.beginDispatch(
        { kind: 'paper', requestId: request.request_id, sessionId: request.session_id },
        exec.signal,
      )
    ) {
      reservation.receipt.release()
      return { ok: false, code: 'background_cycle_protected' }
    }
    dispatchStarted = true
    const submitted = await paper.cycle(request, exec.signal)
    if (!submitted.ok && submitted.code !== 'outcome_uncertain') {
      // A typed refusal completes the dispatch without reporting a fill.
      dispatchStarted = false
      reservation.receipt.release('refused')
      throw new Error(`paper cycle unavailable: ${submitted.code}`)
    }
    let resultData: PaperAiCycleReceipt | undefined = submitted.ok ? submitted.data : undefined
    if (resultData === undefined || pendingPaperStatuses.has(resultData.status)) {
      // Let native ingestion commit its event, then read the original identity once.
      const observe = AbortSignal.timeout(1_250)
      const signal = exec.signal === undefined ? observe : AbortSignal.any([observe, exec.signal])
      await delay(150, undefined, { signal })
      const recovered = await paper.cycleRequest(request.request_id, signal)
      if (recovered.ok) resultData = recovered.data
    }
    if (
      resultData === undefined ||
      resultData.request_id !== request.request_id ||
      resultData.payload_digest !== request.payload_digest ||
      resultData.decision_id !== request.decision.decision_id
    )
      return recordUncertainOutcome(request)
    const accepted = resultData.status === 'filled'
    const uncertain =
      pendingPaperStatuses.has(resultData.status) ||
      resultData.status === 'protected' ||
      resultData.status === 'unknown'
    const status = accepted ? (action === 'flat' ? 'flat' : 'open') : uncertain ? 'uncertain' : 'rejected'
    const committed = reservation.receipt.commit(resultData.decision_id, status)
    return {
      accepted: accepted && !uncertain,
      status,
      decision: {
        id: resultData.decision_id,
        symbol: request.decision.symbol,
        action: request.decision.action,
        targetExposure: request.decision.target_exposure,
      },
      paperReceipt: resultData,
      decisionReceipt: { cycleId, ...committed },
      note: uncertain
        ? `The Python-owned synthetic cycle returned an uncertain terminal state (${resultData.status}); no retry or Bybit action occurred.`
        : 'The Python-owned synthetic fixture/cycle service is authoritative; no Bybit or local AI journal write occurred.',
    }
  } catch (error) {
    if (dispatchStarted && request !== undefined) return recordUncertainOutcome(request)
    reservation.receipt.release()
    throw error
  }
}
