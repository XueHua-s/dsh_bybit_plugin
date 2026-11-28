/** Host tools for candidate discovery, the local AI journal, and the internal paper decision adapter. */
import { normalizeCategory, normalizeSymbol } from './lib/bybit.js'
import type { Candle } from './lib/bybit.js'
import { compactDecision, round2 } from './lib/host-config.js'
import {
  buildBrief,
  buildSymbolBrief,
  closePosition,
  compactContext,
  DECISION_SCHEMA,
  briefHashOf,
  markedEquity,
  normalizeDecision,
  openPosition,
  recordDecision,
  riskGate,
  scoreTrack,
  settleTrack,
} from './lib/ai.js'
import { evidenceEnvelope } from './lib/trust.js'
import { strategyEvidenceReader } from './lib/ai-strategy-evidence.js'
import { decisionSymbols, selectAiSymbols } from './lib/ai-universe.js'
import { persistAiDecision } from './lib/ai-decision-writer.js'
import type { ScheduledDecisionReceipt } from './lib/ai-scheduler.js'
import { buildInternalPaperBrief, runInternalPaperDecision } from './host-tools-ai-paper.js'
import type { HostRuntime } from './host-runtime.js'

export function registerTools(runtime: HostRuntime): void {
  const { ctx, tool, settings, client, engine, testnet, store, getAiUniverse, aiTrack, aiLimits, aiScheduler } = runtime

  ctx.tools.register(
    tool({
      name: 'quant_brief',
      description:
        'Build the AI decision brief: multi-timeframe trend and volatility for each symbol, funding, order-book imbalance, ' +
        'and the risk limits a decision must respect. First call without symbols to inspect the fresh candidate snapshot; then select up to four symbols for detailed evidence. Dashboard filters are not inputs.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        properties: {
          symbols: {
            type: 'array',
            items: { type: 'string' },
            description:
              'AI-selected candidate subset to analyze, up to 4. Omit this on the first call to get the candidate snapshot.',
          },
          category: { type: 'string', enum: ['linear', 'spot'], description: 'Defaults to linear.' },
        },
      },
      async run(args, exec) {
        if (!settings.aiEnabled) throw new Error('the AI track is disabled (aiEnabled: false)')
        if (settings.aiBackgroundEnvironment === 'internal_paper')
          return buildInternalPaperBrief(runtime, args.symbols, exec.signal)
        const category = normalizeCategory(args.category ?? settings.defaultCategory)
        const universe = await getAiUniverse(category, exec.signal).catch(() => null)
        if (universe === null)
          return {
            ok: false,
            code: 'candidate_discovery_unavailable',
            next: 'Discovery failed. End without a proposal.',
          }
        const symbols = args.symbols === undefined ? [] : selectAiSymbols(args.symbols, universe)
        const nativeStatus =
          settings.env === 'testnet' && category === 'linear' && testnet.configured
            ? await testnet.status(exec.signal)
            : undefined
        const strategySymbols = nativeStatus?.ok ? (nativeStatus.data.strategy_symbols ?? []) : []
        const approved = new Set(strategySymbols)
        const [nativePlan, brief] = await Promise.all([
          symbols.length > 0 && symbols.every((symbol) => approved.has(symbol))
            ? testnet.strategyPlan(symbols, exec.signal)
            : undefined,
          symbols.length === 0
            ? null
            : buildBrief({
                client,
                symbols,
                category,
                timeframes: settings.aiTimeframes,
                signal: exec.signal,
                limits: aiLimits(),
                researchEvidence: strategyEvidenceReader(engine, exec.signal),
              }),
        ])
        const track = aiTrack()
        const evidenceReadySymbols =
          brief?.symbols.filter((item) => item.primary.signals !== null).map(({ symbol }) => symbol) ?? []
        let next =
          'Review the detailed evidence and any existing position. Consider new positions only in evidenceReadySymbols.'
        if (brief === null)
          next =
            universe.eligibleCount === 0
              ? 'Discovery returned no eligible candidates. End without a proposal.'
              : 'Choose up to four current candidates and call quant_brief again for their detail.'
        else if (evidenceReadySymbols.length === 0)
          next = 'Selected symbols have insufficient market evidence. End without opening a position.'
        return {
          next,
          ...(brief === null ? {} : { evidenceReadySymbols }),
          brief,
          candidateUniverse: universe,
          decisionSchema: DECISION_SCHEMA,
          track: {
            equityUsd: markedEquity(track, {}).equity,
            openPositions: Object.keys(track.positions),
            openPositionSides: Object.fromEntries(
              Object.values(track.positions).map(({ symbol, side }) => [symbol, side]),
            ),
            decisions: track.decisions.length,
          },
          selectedSymbols: symbols,
          ...(strategySymbols.length ? { testnetStrategySymbols: strategySymbols } : {}),
          ...(nativePlan === undefined ? {} : { testnetAdvisoryPlan: nativePlan }),
        }
      },
    }),
  )

  const decisionRequired = ['symbol', 'action', 'confidence', 'thesis', 'invalidation', 'horizonHours']
  const decisionProperties: Record<string, unknown> = {
    symbol: { type: 'string', description: 'One of the brief symbols.' },
    action: { type: 'string', enum: ['long', 'short', 'flat'], description: 'Open long or short, or close with flat.' },
    sizePct: { type: 'number', description: 'Required for a simulated long or short. Use 1-100 percent of AI equity.' },
    stopPct: { type: 'number', description: 'Required for a simulated long or short. Use 0.2-20 percent from entry.' },
    takePct: { type: 'number', description: 'Take-profit distance in percent, 0-50; 0 means no take-profit.' },
    confidence: {
      type: 'number',
      description: 'Probability this decision makes money, 0-1. Used for calibration scoring.',
    },
    horizonHours: {
      type: 'integer',
      description: 'Hours the thesis stays valid, 1-240; the position closes at market when it expires.',
    },
    thesis: { type: 'string', description: 'One or two sentences a reviewer could falsify.' },
    invalidation: { type: 'string', description: 'The observable event that proves the thesis wrong.' },
    category: { type: 'string', enum: ['linear', 'spot'], description: 'Defaults to linear.' },
  }

  function decisionParameters(backgroundCycleRequired: boolean): Record<string, unknown> {
    const cycleId = { type: 'string', description: 'Exact current background-cycle receipt correlation id.' }
    if (backgroundCycleRequired && settings.aiBackgroundEnvironment === 'internal_paper') {
      const properties = {
        symbol: decisionProperties.symbol,
        action: decisionProperties.action,
        strategyId: { type: 'string', description: 'Copy strategy_id from the selected evidence.' },
        strategyVersion: { type: 'string', description: 'Copy version from the selected evidence.' },
        evidenceDigest: { type: 'string', description: 'Copy evidence_digest from the selected evidence.' },
        targetExposure: { type: 'number', description: 'Signed fraction of equity in [-1, 1].' },
        cycleId,
      }
      return { type: 'object', additionalProperties: false, required: Object.keys(properties), properties }
    }
    return {
      type: 'object',
      additionalProperties: false,
      required: backgroundCycleRequired ? [...decisionRequired, 'cycleId'] : decisionRequired,
      properties: backgroundCycleRequired ? { ...decisionProperties, cycleId } : decisionProperties,
    }
  }

  async function runDecision(
    args: Record<string, unknown>,
    exec: { signal?: AbortSignal },
    backgroundCycleRequired: boolean,
  ): Promise<unknown> {
    if (!settings.aiEnabled) throw new Error('the AI track is disabled (aiEnabled: false)')
    let cycleId: string | undefined
    if (backgroundCycleRequired) {
      if (typeof args.cycleId !== 'string' || args.cycleId.trim() === '') {
        throw new Error('cycleId is required for background decisions')
      }
      cycleId = args.cycleId
    } else if (args.cycleId !== undefined) {
      throw new Error('cycleId is accepted only by quant_decide_background')
    }

    if (backgroundCycleRequired && settings.aiBackgroundEnvironment === 'internal_paper') {
      return runInternalPaperDecision(runtime, args, exec, cycleId as string)
    }

    let receipt: ScheduledDecisionReceipt | undefined
    try {
      const category = normalizeCategory(args.category ?? settings.defaultCategory)
      const currentTrack = aiTrack()
      const track = structuredClone(currentTrack)
      const now = Date.now()
      const symbol = normalizeSymbol(args.symbol)
      const action = typeof args.action === 'string' ? args.action.toLowerCase() : ''
      const hasOpenPosition = track.positions[symbol] !== undefined
      let universe = null
      try {
        universe = await getAiUniverse(category, exec.signal)
      } catch (error) {
        if (action !== 'flat' || !hasOpenPosition) throw error
      }
      const decision = normalizeDecision(
        {
          symbol,
          action: args.action,
          sizePct: args.sizePct,
          stopPct: args.stopPct,
          takePct: args.takePct,
          confidence: args.confidence,
          horizonHours: args.horizonHours,
          thesis: args.thesis,
          invalidation: args.invalidation,
        },
        {
          symbols: decisionSymbols(universe, action, Object.keys(track.positions)),
        },
      )
      if (cycleId !== undefined) {
        const reservation = aiScheduler.reserveDecisionReceipt(cycleId, decision.symbol)
        if (reservation === undefined)
          throw new Error('background decision cycle is stale or its receipt limit is reached')
        if (reservation.kind === 'pending')
          throw new Error('a decision for this symbol is already being persisted in this background cycle')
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
            note: 'This symbol already has a persisted simulated decision in this cycle; this retry performed no new journal write.',
          }
        }
        receipt = reservation.receipt
      }

      const openSymbols = Object.keys(track.positions)
      const marks: Record<string, number> = {}
      const barsBySymbol: Record<string, Candle[]> = {}
      for (const settleSymbol of new Set([...openSymbols, decision.symbol])) {
        const ticker = await client.ticker({ category, symbol: settleSymbol, signal: exec.signal })
        marks[settleSymbol] = ticker.last
        if (openSymbols.includes(settleSymbol)) {
          barsBySymbol[settleSymbol] = await client.klines({
            category,
            symbol: settleSymbol,
            interval: '60',
            limit: 500,
            signal: exec.signal,
          })
        }
      }
      const settled = settleTrack({ track, barsBySymbol, marks, now, feeBps: settings.aiFeeBps })

      const price = marks[decision.symbol]
      if (price === undefined) throw new Error(`no market price available for ${decision.symbol}`)
      const gate = riskGate({ decision, track, price, cfg: settings, now })
      const brief = await buildSymbolBrief({
        client,
        symbol: decision.symbol,
        category,
        timeframes: settings.aiTimeframes,
        signal: exec.signal,
      })
      if (cycleId !== undefined && decision.action !== 'flat' && brief.primary.signals === null) {
        receipt?.release()
        return { ok: false, code: 'background_market_evidence_insufficient' }
      }
      if (cycleId !== undefined && !(await aiScheduler.authorizeDecision(cycleId, exec.signal))) {
        return { ok: false, code: 'background_cycle_protected' }
      }
      const status = decision.action === 'flat' ? 'flat' : gate.allowed ? 'open' : 'rejected'
      const entry = recordDecision(track, decision, {
        price,
        now,
        briefHash: briefHashOf(brief),
        context: compactContext({ at: new Date(now).toISOString(), symbols: [brief] }),
        gate,
        status,
      })
      let position = null
      let closed = null
      if (status === 'open') {
        position = openPosition({ track, decision: entry, price, now, feeBps: settings.aiFeeBps })
      } else if (status === 'flat') {
        closed = closePosition({
          track,
          symbol: decision.symbol,
          price,
          reason: 'model-flat',
          now,
          feeBps: settings.aiFeeBps,
        })
      }
      if (
        receipt !== undefined &&
        !receipt.beginDispatch({ kind: 'local', requestId: entry.id, sessionId: null }, exec.signal)
      ) {
        receipt.release()
        return { ok: false, code: 'background_cycle_protected' }
      }
      const committedReceipt = persistAiDecision({
        store,
        previousTrack: currentTrack,
        nextTrack: track,
        decisionId: entry.id,
        status,
        ...(receipt === undefined ? {} : { receipt }),
      })

      return {
        accepted: status === 'open' || status === 'flat',
        status,
        decision: {
          id: entry.id,
          symbol: entry.symbol,
          action: entry.action,
          sizePct: entry.sizePct,
          stopPct: entry.stopPct,
          takePct: entry.takePct,
          horizonHours: entry.horizonHours,
          confidence: entry.confidence,
          evidence: {
            thesis: evidenceEnvelope(entry.thesis, 'agent'),
            invalidation: evidenceEnvelope(entry.invalidation, 'agent'),
          },
        },
        price,
        gate: { allowed: gate.allowed, checks: gate.checks, reasons: gate.reasons },
        position,
        closed,
        settled,
        track: markedEquity(track, marks),
        limits: aiLimits(),
        ...(committedReceipt === undefined || cycleId === undefined
          ? {}
          : { decisionReceipt: { cycleId, ...committedReceipt } }),
        note:
          status === 'rejected'
            ? 'The risk gate refused this decision and it was journaled without a fill. Reduce sizePct or tighten stopPct, or decide flat.'
            : 'The decision is journaled with its brief hash, thesis, and invalidation; quant_review scores it later.',
      }
    } catch (error) {
      receipt?.release()
      throw error
    }
  }

  ctx.tools.register(
    tool({
      name: 'quant_decide',
      description:
        'Record one simulated AI decision. The code-owned risk gate checks per-trade risk, position cap, open positions, daily loss and drawdown. Use quant_decide_background only inside the scheduled loop.',
      parameters: decisionParameters(false),
      run: (args, exec) => runDecision(args, exec, false),
    }),
  )
  ctx.tools.register(
    tool({
      name: 'quant_decide_background',
      description:
        'Scheduled-loop-only simulated decision tool. Requires the exact current cycleId and returns an idempotent write receipt after persistence.',
      parameters: decisionParameters(true),
      run: (args, exec) => runDecision(args, exec, true),
    }),
  )

  ctx.tools.register(
    tool({
      name: 'quant_review',
      description:
        'Score the AI track: hit rate, expectancy, average R, confidence calibration (Brier), max drawdown, recent and worst ' +
        'decisions with their results, and a buy-and-hold baseline over the same window. Use it to decide whether the process is working.',
      parameters: {
        type: 'object',
        additionalProperties: false,
        properties: {
          category: { type: 'string', enum: ['linear', 'spot'], description: 'Defaults to linear.' },
          decisions: { type: 'integer', description: 'How many recent decisions to include, 1-15; defaults to 6.' },
        },
      },
      async run(args, exec) {
        if (!settings.aiEnabled) throw new Error('the AI track is disabled (aiEnabled: false)')
        const category = normalizeCategory(args.category ?? settings.defaultCategory)
        const track = aiTrack()
        const now = Date.now()
        const marks: Record<string, number> = {}
        const barsBySymbol: Record<string, Candle[]> = {}
        for (const symbol of Object.keys(track.positions)) {
          const ticker = await client.ticker({ category, symbol, signal: exec.signal })
          marks[symbol] = ticker.last
          barsBySymbol[symbol] = await client.klines({
            category,
            symbol,
            interval: '60',
            limit: 500,
            signal: exec.signal,
          })
        }
        const settled = settleTrack({ track, barsBySymbol, marks, now, feeBps: settings.aiFeeBps })
        const scorecard = scoreTrack({ track, marks })
        const limit = Math.min(Math.max(Math.trunc(Number(args.decisions ?? 6)), 1), 15)
        const recent = track.decisions.slice(-limit).toReversed().map(compactDecision)
        const worst = track.decisions
          .filter((entry) => entry.status === 'closed' && entry.result !== null && entry.result.pnlUsd < 0)
          .sort((left, right) => (left.result?.pnlUsd ?? 0) - (right.result?.pnlUsd ?? 0))
          .slice(0, 3)
          .map(compactDecision)

        let baseline = null
        const reference = track.decisions.at(-1)?.symbol
        if (reference !== undefined) {
          const bars = await client.klines({
            category,
            symbol: reference,
            interval: '60',
            limit: 1000,
            signal: exec.signal,
          })
          const history = bars.filter((bar) => bar.t >= track.createdAt)
          const first = history[0]
          const last = history.at(-1)
          if (first !== undefined && last !== undefined && history.length >= 2) {
            baseline = {
              symbol: reference,
              from: new Date(first.t).toISOString(),
              bars: history.length,
              buyHoldPct: round2(((last.c - first.c) / first.c) * 100),
            }
          }
        }
        store.mutate(() => null)

        return {
          settled,
          scorecard,
          baseline,
          comparison:
            baseline === null
              ? null
              : {
                  aiPct: scorecard.book.totalReturnPct,
                  buyHoldPct: baseline.buyHoldPct,
                  deltaPct: round2(scorecard.book.totalReturnPct - baseline.buyHoldPct),
                },
          recent,
          worst,
          limits: aiLimits(),
          note: 'A positive delta over a few dozen decisions is noise, not skill. Watch the Brier score fall and the per-decision expectancy rise before trusting it.',
        }
      },
    }),
  )
}
