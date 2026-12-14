/** Full current evidence types plus lossless legacy fact extensions; no inferred producer provenance. */
import { researchSchema } from '@bybit-quant/quant-api-client'
import { sentimentToolOutput } from './sentiment-evidence.js'
import { RESEARCH_REFERENCE_IDS } from './repository-evidence.js'
import {
  researchInstrumentOutput,
  analystOutput,
  researchProposalOutput,
  frozenSummaryFields,
} from './research-report-output.js'
import { bookPressureOutput, briefSignals, framesOutput, strategyIdeaOutput } from './ai-market-output.js'
import {
  type Shape,
  array,
  choices,
  integer,
  literal,
  nullable,
  number,
  object,
  sha256,
  text,
  timestamp,
  untrustedText,
} from './ai-research-schema.js'

const sentiment = sentimentToolOutput(researchInstrumentOutput).oneOf[0]!.properties
function schema(value: unknown): Shape {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new Error('invalid_evidence_schema')
  return value as Shape
}
export const sentimentEvidenceOutput = schema(sentiment.evidence)
const coverage = schema(sentiment.coverage)
const repositories = array(
  object({
    id: choices(RESEARCH_REFERENCE_IDS),
    repository: text,
    defaultBranch: text,
    commit: text,
    license: text,
    sourcePath: text,
    sourceSha256: sha256,
    reviewedOn: text,
    sourceUrl: text,
    checkedAt: timestamp,
    verification: choices(['matched', 'unavailable', 'digest_mismatch']),
    observation: untrustedText('github'),
  }),
)
const reviews = researchSchema('ScheduledResearchReviews', true)
const reviewArray = (reviews.properties as Record<string, Shape>).items!
const review = reviewArray.items as Shape
const scheduledReview = {
  ...review,
  properties: { ...(review.properties as Shape), freshness: choices(['current', 'stale']) },
  required: [...(review.required as string[]), 'freshness'],
}
const legacyFacts = (known: Shape): Shape => ({
  ...object(known, []),
  additionalProperties: true,
  description:
    'Known fields are checked. Legacy extensions are retained as bounded lossless untrusted JSON; acceptance does not prove current-producer provenance.',
})
export const researchFactsOutput = object({
  market: nullable(
    legacyFacts({
      venue: text,
      price: { ...number, exclusiveMinimum: 0 },
      priceObservedAt: timestamp,
      turnover24hUsd: number,
      change24hPct: number,
      liquidity: bookPressureOutput,
      spreadBps: number,
    }),
  ),
  technical: nullable(legacyFacts({ frames: framesOutput, signals: briefSignals })),
  sentiment: nullable(
    legacyFacts({
      fundingRatePct: nullable(number),
      fundingHistoryPct: nullable(array(number)),
      openInterest: nullable(number),
      coverage: nullable(coverage),
    }),
  ),
  strategy: nullable(
    legacyFacts({
      ideas: array(strategyIdeaOutput),
      snapshot_status: choices(['fresh', 'stale', 'empty', 'unavailable']),
      repositoryCoverage: array(
        object({
          id: choices(RESEARCH_REFERENCE_IDS),
          verification: choices(['matched', 'unavailable', 'digest_mismatch']),
        }),
      ),
      scheduled_review: scheduledReview,
    }),
  ),
  risk: nullable(
    legacyFacts({
      riskPerTradePct: number,
      maxPositionPct: number,
      maxOpenPositions: integer,
      maxDailyLossPct: number,
      maxDrawdownPct: number,
      roundTripCostBps: number,
      minimumNotionalUsd: nullable(number),
    }),
  ),
})
export const researchSnapshotOutput = object(
  {
    ...(researchInstrumentOutput.properties as Shape),
    dataTimestamp: timestamp,
    referencePrice: { ...number, exclusiveMinimum: 0 },
    maximumExposure: { ...number, exclusiveMinimum: 0, maximum: 1 },
    maximumLossFraction: { ...number, exclusiveMinimum: 0, maximum: 1 },
    strategyIds: array(text),
    facts: researchFactsOutput,
    externalSentiment: sentimentEvidenceOutput,
    externalRepositories: repositories,
  },
  [
    'symbol',
    'category',
    'dataTimestamp',
    'referencePrice',
    'maximumExposure',
    'maximumLossFraction',
    'strategyIds',
    'facts',
  ],
)
export const frozenResearchOutput = object({
  ...frozenSummaryFields,
  proposal: researchProposalOutput,
  evidence: object({ snapshot: researchSnapshotOutput, analyst_reports: array(analystOutput) }),
})
export const researchTriggerOutput = object({ scheduleSha256: sha256, evidenceSha256: sha256, windowEndMs: timestamp })
export const researchPurpose = literal('research_only')
