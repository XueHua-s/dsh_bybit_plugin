/** Local journal accounting and Python-owned paper cycle projections are distinct contracts. */
import {
  type Shape,
  array,
  boolean,
  choices,
  integer,
  literal,
  nullable,
  number,
  object,
  text,
  union,
  untrustedText,
} from './ai-research-schema.js'
import { aiLimitsOutput } from './ai-market-output.js'

const action = choices(['long', 'short', 'flat'])
const side = choices(['long', 'short'])
const status = choices(['open', 'flat', 'rejected', 'uncertain', 'queued'])
const numericFields = (names: string[]): Shape => Object.fromEntries(names.map((name) => [name, number]))
const stringFields = (names: string[]): Shape => Object.fromEntries(names.map((name) => [name, text]))
export const decimalText: Shape = {
  type: 'string',
  pattern: '^[+-]?(?:[0-9]+(?:\\.[0-9]*)?|\\.[0-9]+)(?:[eE][+-]?[0-9]+)?$',
}
const positionFields = {
  symbol: text,
  side,
  ...numericFields(['entryPrice', 'notionalUsd', 'qty', 'stopPrice']),
  takePrice: nullable(number),
  openedAt: integer,
  horizonHours: number,
  decisionId: text,
  entryFeeUsd: number,
}
const position = object(positionFields)
const close = object({
  symbol: text,
  side,
  ...numericFields(['entryPrice', 'exitPrice', 'pnlUsd', 'pnlPct']),
  reason: text,
})
const book = object({
  ...numericFields(['equity', 'realizedEquity', 'unrealizedPnlUsd', 'totalReturnPct', 'maxDrawdownPct', 'feesPaidUsd']),
  positions: array(object({ ...positionFields, ...numericFields(['markPrice', 'unrealizedPnlUsd', 'unrealizedPct']) })),
})
const gateFields = { checks: array(object({ name: text, ok: boolean, detail: text })), reasons: array(text) }
const result = object({
  exitPrice: number,
  exitTime: integer,
  reason: text,
  pnlUsd: number,
  pnlPct: number,
  rMultiple: nullable(number),
  bars: integer,
})
const evidence = object({ thesis: untrustedText('agent'), invalidation: untrustedText('agent') })
const decision = object({
  id: text,
  symbol: text,
  action,
  ...numericFields(['sizePct', 'stopPct', 'takePct', 'horizonHours', 'confidence']),
  evidence,
})
const receiptFields = { cycleId: text, decisionId: text, status, persistedAt: integer }
const duplicate = object(
  { accepted: boolean, status, duplicate: literal(true), decisionReceipt: object(receiptFields), note: text },
  ['accepted', 'status', 'duplicate', 'decisionReceipt'],
)
const local = (state: 'open' | 'flat' | 'rejected') =>
  object(
    {
      accepted: literal(state !== 'rejected'),
      status: literal(state),
      decision,
      price: number,
      gate: object({ allowed: literal(state !== 'rejected'), ...gateFields }),
      position: state === 'open' ? position : { type: 'null' },
      closed: state === 'flat' ? nullable(close) : { type: 'null' },
      settled: array(close),
      track: book,
      limits: aiLimitsOutput,
      decisionReceipt: object({ ...receiptFields, status: literal(state) }),
      note: text,
    },
    ['accepted', 'status', 'decision', 'price', 'gate', 'position', 'closed', 'settled', 'track', 'limits', 'note'],
  )

const paperDecision = object({ id: text, symbol: text, action, targetExposure: number })
const paperReceipt = object({
  schema_version: literal('1'),
  request_id: text,
  payload_digest: text,
  decision_id: text,
  status: choices([
    'abstained',
    'claimed',
    'rejected',
    'selected',
    'risk_rejected',
    'admitted',
    'accepted',
    'partially_filled',
    'filled',
    'protected',
    'unknown',
  ]),
  reason: nullable(text),
  command_id: nullable(text),
  native_client_order_id: nullable(text),
})
const paper = (state: 'open' | 'flat' | 'rejected' | 'uncertain') =>
  object({
    accepted: literal(state === 'open' || state === 'flat'),
    status: literal(state),
    decision: paperDecision,
    paperReceipt,
    decisionReceipt: object({ ...receiptFields, status: literal(state) }),
    note: text,
  })
const uncertain = object({
  accepted: literal(false),
  status: literal('uncertain'),
  decision: paperDecision,
  decisionReceipt: object({ ...receiptFields, status: literal('uncertain') }),
  recovery: object({ action: literal('query_request'), request_id: text }),
  note: text,
})
export const aiDecisionOutput = union(
  local('open'),
  local('flat'),
  local('rejected'),
  duplicate,
  paper('open'),
  paper('flat'),
  paper('rejected'),
  paper('uncertain'),
  uncertain,
)

const compact = object({
  time: text,
  symbol: text,
  action,
  sizePct: number,
  confidence: number,
  status: choices(['open', 'closed', 'flat', 'rejected']),
  evidence,
  result: nullable(result),
})
const baseline = object({ symbol: text, from: text, bars: integer, buyHoldPct: number })
export const aiReviewOutput = object({
  settled: array(close),
  scorecard: object({
    decisions: integer,
    directional: integer,
    flat: integer,
    closed: integer,
    open: integer,
    ...Object.fromEntries(
      ['hitRatePct', 'avgPnlPct', 'avgRMultiple', 'expectancyUsd', 'profitFactor', 'brier'].map((name) => [
        name,
        nullable(number),
      ]),
    ),
    calibration: array(object({ range: text, count: integer, avgConfidence: number, hitRate: number })),
    book,
    curve: array(object({ t: number, e: number })),
  }),
  baseline: nullable(baseline),
  comparison: nullable(object({ aiPct: number, buyHoldPct: number, deltaPct: number })),
  recent: array(compact),
  worst: array(compact),
  limits: aiLimitsOutput,
  note: text,
})

const paperRules = object(
  stringFields(['base_currency', 'price_increment', 'size_increment', 'min_quantity', 'max_quantity', 'min_notional']),
)
const selectorEvidence = object({
  strategy_id: text,
  version: text,
  evidence_digest: text,
  ready_signal: boolean,
  current_status: literal('approved'),
  validation_status: literal('paper_passed'),
})
const selected = object({
  symbol: text,
  snapshot_id: text,
  observed_at_ns: integer,
  expires_at_ns: integer,
  bid: decimalText,
  ask: decimalText,
  bid_size: decimalText,
  ask_size: decimalText,
  rules: paperRules,
  candleCount: integer,
  firstClose: decimalText,
  recentCloses: array(decimalText),
  selector_evidence: array(selectorEvidence),
})
const paperBriefFields = {
  next: text,
  brief: { type: 'null' },
  candidateUniverse: object({
    status: literal('fresh'),
    category: literal('linear'),
    observedAt: integer,
    expiresAt: integer,
    catalogueSize: integer,
    eligibleCount: integer,
    candidates: array(object({ symbol: text, bid: decimalText, ask: decimalText })),
  }),
  selectedSymbols: array(text),
  selectedCandidates: array(selected),
}
export const paperAiBriefOutput = union(
  object({
    ...paperBriefFields,
    selectedSymbols: { ...array(text), maxItems: 0 },
    selectedCandidates: { ...array(selected), maxItems: 0 },
  }),
  object({
    ...paperBriefFields,
    selectedSymbols: { ...array(text), minItems: 1, maxItems: 4 },
    selectedCandidates: { ...array(selected), minItems: 1, maxItems: 4 },
    account: object({
      equity_usdt: decimalText,
      limits: object(
        Object.fromEntries(
          [
            'max_position_usdt',
            'max_leverage',
            'max_daily_loss_fraction',
            'max_drawdown_fraction',
            'max_account_exposure_usdt',
          ].map((name) => [name, decimalText]),
        ),
      ),
    }),
  }),
)
