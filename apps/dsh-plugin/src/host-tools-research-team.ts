import { SUBMIT_CHALLENGE_TOOL } from './lib/research-thesis-challenge.js'
import { CHALLENGE_PARAMETERS } from './lib/research-challenge-form.js'
import type { ScheduledResearchReview } from '@bybit-quant/quant-api-client'
import type { HostRuntime } from './host-runtime.js'
import { buildSymbolBrief } from './lib/ai-market.js'
import { strategyEvidenceReader } from './lib/ai-strategy-evidence.js'
import type { AiCandidate } from './lib/ai-universe.js'
import {
  readSentimentEvidence,
  sentimentCoverage,
  sentimentToolOutput,
  type SentimentEvidence,
} from './lib/sentiment-evidence.js'
import { readResearchReference, RESEARCH_REFERENCE_IDS } from './lib/repository-evidence.js'
import {
  readRepositoryReference,
  REFERENCE_DESCRIPTION,
  REFERENCE_INPUT,
  REFERENCE_OUTPUT,
} from './lib/repository-reference.js'
import { createRepositoryTargetGuard } from './lib/repository-reference-target.js'
import { researchToolOutput, researchToolRun } from './lib/research-tool-output.js'
import { validToolArguments } from './lib/tool-arguments.js'
import {
  RESEARCH_ID,
  RESEARCH_ABSTENTION_PARAMETERS,
  RESEARCH_SUBMISSION_PARAMETERS,
  SCHEDULED_REVIEW_PARAMETERS,
  SUBMIT_ABSTENTION_TOOL,
  SUBMIT_RESEARCH_TOOL,
  SUBMIT_SCHEDULED_REVIEW_TOOL,
  exactKeys,
  record,
  readResearchSubmission,
  type ResearchInstrument,
  type ResearchSnapshot,
} from './lib/research-team-contract.js'

const SYMBOL = /^[A-Z0-9]{1,24}USDT$/u
const STRATEGY_ID = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/u
const unavailable = { ok: false, code: 'research_role_unavailable' } as const
const instrumentOutput = {
  type: 'object',
  additionalProperties: false,
  required: ['symbol', 'category'],
  properties: { symbol: { type: 'string' }, category: { type: 'string', enum: ['linear', 'spot'] } },
}
const instrumentParameters = {
  ...instrumentOutput,
  properties: { ...instrumentOutput.properties, symbol: { type: 'string', pattern: SYMBOL.source } },
}
const jobParameters = {
  type: 'object',
  additionalProperties: false,
  required: ['jobId'],
  properties: { jobId: { type: 'string', pattern: RESEARCH_ID.source } },
}

function researchInstrument(args: Record<string, unknown>): ResearchInstrument {
  exactKeys(args, ['symbol', 'category'])
  const { symbol, category } = args
  if (typeof symbol !== 'string' || !SYMBOL.test(symbol) || (category !== 'linear' && category !== 'spot')) {
    throw new Error('invalid_research_arguments')
  }
  return { symbol, category }
}

async function researchCandidate(runtime: HostRuntime, { symbol, category }: ResearchInstrument, signal: AbortSignal) {
  const universe = await runtime.researchMarket.universe(category, signal)
  const candidate = universe.candidates.find((item) => item.symbol === symbol)
  if (candidate === undefined || Date.now() >= universe.expiresAt) throw new Error('research_symbol_ineligible')
  return { candidate, dataTimestamp: universe.observedAt }
}

function sentimentFacts(candidate: AiCandidate, fundingHistoryPct: number[] | null, sources?: SentimentEvidence) {
  return {
    fundingRatePct: candidate.fundingRatePct ?? null,
    fundingHistoryPct,
    openInterest: candidate.openInterest ?? null,
    coverage: sources === undefined ? null : sentimentCoverage(sources),
  }
}

export function isCurrentScheduledReview(review: ScheduledResearchReview, now: number): boolean {
  return review.recorded_at_ms <= now && now < review.valid_until_ms
}

export async function publicResearchSnapshot(
  runtime: HostRuntime,
  request: ResearchInstrument,
  signal: AbortSignal,
  scheduled?: ScheduledResearchReview,
): Promise<ResearchSnapshot> {
  const { symbol, category } = request
  const { candidate } = await researchCandidate(runtime, request, signal)
  const [detail, externalSentiment, externalRepositories, review] = await Promise.all([
    buildSymbolBrief({
      client: runtime.researchMarket.client,
      symbol,
      category,
      timeframes: runtime.settings.aiTimeframes,
      signal,
      ...(scheduled === undefined ? { researchEvidence: strategyEvidenceReader(runtime.engine, signal) } : {}),
    }),
    scheduled === undefined ? readSentimentEvidence(candidate.baseCoin, signal) : undefined,
    scheduled === undefined ? Promise.all(RESEARCH_REFERENCE_IDS.map((id) => readResearchReference(id, signal))) : [],
    scheduled ??
      (category === 'linear'
        ? runtime.engine.researchLab
            .scheduledReviews({ signal })
            .then((result) => (result.ok ? result.data.items.find((item) => item.symbol === symbol) : undefined))
        : undefined),
  ])
  const strategy = detail.strategyEvidence
  const readyIdeas =
    strategy?.status === 'available' &&
    strategy.symbol === symbol &&
    strategy.market === category &&
    strategy.snapshot_status === 'fresh' &&
    Array.isArray(strategy.strategies)
      ? strategy.strategies
          .map(record)
          .filter(
            (idea) =>
              idea.ready === true &&
              typeof idea.strategy_id === 'string' &&
              STRATEGY_ID.test(idea.strategy_id) &&
              Array.isArray(idea.supported_markets) &&
              idea.supported_markets.includes(category),
          )
      : []
  const limits = runtime.aiLimits()
  return {
    ...request,
    dataTimestamp: detail.priceObservedAt,
    referencePrice: detail.price,
    maximumExposure: limits.maxPositionPct / 100,
    maximumLossFraction: limits.riskPerTradePct / 100,
    strategyIds:
      scheduled === undefined
        ? readyIdeas.flatMap((idea) => (typeof idea.strategy_id === 'string' ? [idea.strategy_id] : []))
        : [],
    ...(externalSentiment === undefined ? {} : { externalSentiment, externalRepositories }),
    facts: {
      market: {
        venue: 'bybit_testnet',
        price: detail.price,
        priceObservedAt: detail.priceObservedAt,
        turnover24hUsd: detail.turnover24hUsd,
        change24hPct: detail.change24hPct,
        liquidity: detail.book,
        spreadBps: candidate.spreadBps,
      },
      technical: detail.primary.signals === null ? null : { frames: detail.frames, signals: detail.primary.signals },
      sentiment: sentimentFacts(candidate, category === 'linear' ? detail.fundingHistoryPct : null, externalSentiment),
      strategy: {
        ...(scheduled === undefined
          ? {
              ideas: readyIdeas,
              snapshot_status: strategy?.snapshot_status ?? 'unavailable',
              repositoryCoverage: externalRepositories.map(({ id, verification }) => ({ id, verification })),
            }
          : {}),
        ...(review === undefined
          ? {}
          : {
              scheduled_review: {
                ...review,
                freshness: isCurrentScheduledReview(review, Date.now()) ? 'current' : 'stale',
              },
            }),
      },
      risk: {
        riskPerTradePct: limits.riskPerTradePct,
        maxPositionPct: limits.maxPositionPct,
        maxOpenPositions: limits.maxOpenPositions,
        maxDailyLossPct: limits.maxDailyLossPct,
        maxDrawdownPct: limits.maxDrawdownPct,
        roundTripCostBps: detail.roundTripCostBps,
        minimumNotionalUsd: candidate.rules.minimumNotionalUsd ?? null,
      },
    },
  }
}

export function registerResearchTeamTools(runtime: HostRuntime): void {
  const { ctx, tool, settings, researchTeam } = runtime
  const referenceTargets = createRepositoryTargetGuard(ctx)
  ctx.tools.register(
    tool({
      name: 'quant_start_research_team',
      description: 'Start a DSH analyst team for an eligible public Testnet instrument and return its research job ID.',
      parameters: instrumentParameters,
      outputSchema: researchToolOutput('start'),
      run: researchToolRun('start', async (args, execution) => {
        if (settings.env !== 'testnet' || !settings.aiEnabled || execution.signal?.aborted) return unavailable
        try {
          if (!validToolArguments(instrumentParameters, args)) throw new Error('invalid_research_arguments')
          const request = researchInstrument(args)
          return researchTeam.start(request, (signal) => publicResearchSnapshot(runtime, request, signal))
        } catch {
          return { ok: false, code: 'invalid_research_arguments' }
        }
      }),
    }),
  )

  ctx.tools.register(
    tool({
      name: 'quant_analyze_sentiment',
      description:
        'Compare Testnet funding and open interest with bounded public headlines and discussion for an eligible research instrument.',
      parameters: instrumentParameters,
      outputSchema: sentimentToolOutput(instrumentOutput),
      async run(args, execution) {
        if (settings.env !== 'testnet' || !settings.aiEnabled || execution.signal?.aborted) return unavailable
        let request: ResearchInstrument
        try {
          if (!validToolArguments(instrumentParameters, args)) throw new Error('invalid_research_arguments')
          request = researchInstrument(args)
        } catch {
          return { ok: false, code: 'invalid_research_arguments' }
        }
        const deadline = AbortSignal.timeout(15_000)
        const signal = execution.signal === undefined ? deadline : AbortSignal.any([deadline, execution.signal])
        try {
          const { candidate, dataTimestamp } = await researchCandidate(runtime, request, signal)
          const [evidence, funding] = await Promise.all([
            readSentimentEvidence(candidate.baseCoin, signal),
            request.category === 'linear'
              ? runtime.researchMarket.client.funding({ ...request, limit: 3, signal }).catch(() => null)
              : Promise.resolve(null),
          ])
          signal.throwIfAborted()
          return {
            ok: true,
            purpose: 'research_only',
            instrument: request,
            dataTimestamp,
            ...sentimentFacts(
              candidate,
              funding
                ?.slice(0, 3)
                .map((row) => row.ratePct)
                .filter(Number.isFinite) ?? null,
              evidence,
            ),
            evidence,
          }
        } catch {
          return { ok: false, code: 'sentiment_market_unavailable' }
        }
      },
    }),
  )

  ctx.tools.register(
    tool({
      name: 'quant_get_research_reference',
      description: REFERENCE_DESCRIPTION,
      parameters: REFERENCE_INPUT,
      outputSchema: REFERENCE_OUTPUT,
      async run(args, execution) {
        if (settings.env !== 'testnet' || !settings.aiEnabled || execution.signal?.aborted) return unavailable
        const result = await readRepositoryReference(args, execution.signal, referenceTargets.forAgent(execution.agent))
        if (execution.signal?.aborted) return unavailable
        return result
      },
    }),
  )

  ctx.tools.register(
    tool({
      name: 'quant_get_research_team',
      description: 'Read a research team job, specialist receipts and its advisory proposal by job ID.',
      concurrent: true,
      parameters: jobParameters,
      outputSchema: researchToolOutput('get'),
      run: researchToolRun('get', async (args) => {
        try {
          if (!validToolArguments(jobParameters, args)) throw new Error('invalid_research_id')
          exactKeys(args, ['jobId'])
          if (typeof args.jobId !== 'string' || !RESEARCH_ID.test(args.jobId)) throw new Error('invalid_research_id')
          return researchTeam.status(args.jobId)
        } catch {
          return { ok: false, code: 'invalid_research_id' }
        }
      }),
    }),
  )

  for (const target of [
    {
      name: SUBMIT_CHALLENGE_TOOL,
      parameters: CHALLENGE_PARAMETERS,
      submit: (ticket: string, value: unknown) => researchTeam.submit(ticket, value, 'challenge'),
      description:
        'Challenge the exact frozen research proposal with a counter-case, evidence IDs and measurable price criterion. No trading authority.',
    },
    {
      name: SUBMIT_RESEARCH_TOOL,
      parameters: RESEARCH_SUBMISSION_PARAMETERS,
      submit: researchTeam.submit,
      description: 'Return one structured report for your current DSH research role and its single-use ticket.',
    },
    {
      name: SUBMIT_ABSTENTION_TOOL,
      parameters: RESEARCH_ABSTENTION_PARAMETERS,
      submit: researchTeam.submitAbstention,
      description: 'Explain why the current DSH research team abstains from a directional proposal.',
    },
    {
      name: SUBMIT_SCHEDULED_REVIEW_TOOL,
      parameters: SCHEDULED_REVIEW_PARAMETERS,
      submit: (ticket: string, value: unknown) => researchTeam.submit(ticket, value, 'scheduled_review'),
      description: 'Assess the pinned scheduled review and confirm the forecast error relation to its baseline.',
    },
  ]) {
    ctx.tools.register(
      tool({
        name: target.name,
        description: target.description,
        concurrent: true,
        parameters: target.parameters,
        outputSchema: researchToolOutput('submit'),
        run: researchToolRun('submit', async (args, execution) => {
          if (execution.signal?.aborted) return unavailable
          try {
            const { ticket, report } = readResearchSubmission(args)
            if (!validToolArguments(target.parameters, args)) return { ok: false, code: 'research_report_invalid' }
            return target.submit(ticket, report)
          } catch {
            return { ok: false, code: 'invalid_research_arguments' }
          }
        }),
      }),
    )
  }
}
