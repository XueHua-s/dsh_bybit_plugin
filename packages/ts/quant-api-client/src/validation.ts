import { Ajv2020 } from 'ajv/dist/2020.js'
import { schema } from './generated/schema.js'
import { schema as paperSchema } from './generated/paper-schema.js'
import { schema as testnetSchema } from './generated/testnet-schema.js'
import { schema as mainnetSchema } from './generated/mainnet-schema.js'
import { schema as demoSchema } from './generated/demo-schema.js'
import { schema as dshSchema } from './generated/dsh-schema.js'
import type { components as PaperComponents } from './generated/paper-paths.js'
import type { components as TestnetComponents } from './generated/testnet-paths.js'
import type { components as MainnetComponents } from './generated/mainnet-paths.js'
import type { components as DemoComponents } from './generated/demo-paths.js'
import type { components as DshComponents } from './generated/dsh-paths.js'
import type { components } from './generated/paths.js'

const ajv = new Ajv2020({ strict: false, allErrors: false, validateFormats: false })
ajv.addSchema(schema)
ajv.addSchema(paperSchema)
ajv.addSchema(testnetSchema)
ajv.addSchema(mainnetSchema)
ajv.addSchema(demoSchema)
ajv.addSchema(dshSchema)
const validators = {
  DshConnectAction: ajv.compile({ $ref: `${dshSchema.$id}#/components/schemas/DshConnectAction` }),
  DshOAuthAttempt: ajv.compile({ $ref: `${dshSchema.$id}#/components/schemas/DshOAuthAttempt` }),
  DshOAuthStatus: ajv.compile({ $ref: `${dshSchema.$id}#/components/schemas/DshOAuthStatus` }),
  DshAgentStatus: ajv.compile({ $ref: `${dshSchema.$id}#/components/schemas/DshAgentStatus` }),
  DshDecisionResponse: ajv.compile({ $ref: `${dshSchema.$id}#/components/schemas/DshDecisionResponse` }),
  HealthResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/HealthResponse` }),
  SessionRequest: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/SessionRequest` }),
  SubmitRequest: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/SubmitRequest` }),
  PaperStatus: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/PaperStatus` }),
  TradingBook: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/TradingBook` }),
  TradingReadStatus: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/TradingReadStatus` }),
  TradingAccount: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/TradingAccount` }),
  TradingPositions: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/TradingPositions` }),
  TradingOrders: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/TradingOrders` }),
  TradingEvent: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/TradingEvent` }),
  TradingEventPage: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/TradingEventPage` }),
  PaperRiskObservation: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/PaperRiskObservation` }),
  CommandResponse: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/CommandResponse` }),
  FixtureSnapshot: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/FixtureSnapshot` }),
  DecisionRequest: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/DecisionRequest` }),
  CycleReceipt: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/CycleReceipt` }),
  PaperError: ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/PaperError` }),
  MarketResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/MarketResponse` }),
  InstrumentMetadataResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/InstrumentMetadataResponse` }),
  InstrumentCatalogPage: ajv.compile({ $ref: `${schema.$id}#/components/schemas/InstrumentCatalogPage` }),
  OrderBookResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/OrderBookResponse` }),
  LiquidationsResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/LiquidationsResponse` }),
  RecentTradesResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/RecentTradesResponse` }),
  VenueEvidenceResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/VenueEvidenceResponse` }),
  FactorRequest: ajv.compile({ $ref: `${schema.$id}#/components/schemas/FactorRequest` }),
  CandidateRequest: ajv.compile({ $ref: `${schema.$id}#/components/schemas/CandidateRequest` }),
  CandidateValidationRequest: ajv.compile({ $ref: `${schema.$id}#/components/schemas/CandidateValidationRequest` }),
  ModelEvaluationRequest: ajv.compile({ $ref: `${schema.$id}#/components/schemas/ModelEvaluationRequest` }),
  LabReport: ajv.compile({ $ref: `${schema.$id}#/components/schemas/LabReport` }),
  ScheduledResearchReviews: ajv.compile({ $ref: `${schema.$id}#/components/schemas/ScheduledResearchReviews` }),
  StrategyCandidateList: ajv.compile({ $ref: `${schema.$id}#/components/schemas/StrategyCandidateList` }),
  StrategyCatalog: ajv.compile({ $ref: `${schema.$id}#/components/schemas/StrategyCatalog` }),
  StrategyDetail: ajv.compile({ $ref: `${schema.$id}#/components/schemas/StrategyDetail` }),
  StrategyStudy: ajv.compile({ $ref: `${schema.$id}#/components/schemas/StrategyStudy` }),
  StrategyBacktestReceipt: ajv.compile({ $ref: `${schema.$id}#/components/schemas/StrategyBacktestReceipt` }),
  StrategyEvidenceResponse: ajv.compile({ $ref: `${schema.$id}#/components/schemas/StrategyEvidenceResponse` }),
  TestnetStatus: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetStatus` }),
  TestnetEntryReceipt: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetEntryReceipt` }),
  TestnetCommand: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetCommand` }),
  TestnetStrategyPlan: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetStrategyPlan` }),
  TestnetActivationReceipt: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetActivationReceipt` }),
  TestnetActivationSet: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetActivationSet` }),
  TestnetStrategyReceipt: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetStrategyReceipt` }),
  TestnetStrategyHistory: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetStrategyHistory` }),
  TestnetStrategyExecutionEvidence: ajv.compile({
    $ref: `${testnetSchema.$id}#/components/schemas/TestnetStrategyExecutionEvidence`,
  }),
  TestnetStrategyPerformance: ajv.compile({
    $ref: `${testnetSchema.$id}#/components/schemas/TestnetStrategyPerformance`,
  }),
  NativeRiskObservation: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/NativeRiskObservation` }),
  VenueHistoryView: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/VenueHistoryView` }),
  VenueHistoryError: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/VenueHistoryError` }),
  TestnetReadError: ajv.compile({ $ref: `${testnetSchema.$id}#/components/schemas/TestnetReadError` }),
  MainnetOwnerStatus: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetOwnerStatus` }),
  MainnetTradingBook: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetTradingBook` }),
  DemoOwnerStatus: ajv.compile({ $ref: `${demoSchema.$id}#/components/schemas/DemoOwnerStatus` }),
  DemoTradingBook: ajv.compile({ $ref: `${demoSchema.$id}#/components/schemas/DemoTradingBook` }),
  DemoCommand: ajv.compile({ $ref: `${demoSchema.$id}#/components/schemas/DemoCommand` }),
  DemoEntryReceipt: ajv.compile({ $ref: `${demoSchema.$id}#/components/schemas/DemoEntryReceipt` }),
  MainnetObservationError: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetObservationError` }),
  MainnetApprovalPreview: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetApprovalPreview` }),
  MainnetGranted: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetGranted` }),
  MainnetStopped: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetStopped` }),
  MainnetEmergencyStopped: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetEmergencyStopped` }),
  MainnetPositionExitApproved: ajv.compile({
    $ref: `${mainnetSchema.$id}#/components/schemas/MainnetPositionExitApproved`,
  }),
  MainnetPositionExitPreview: ajv.compile({
    $ref: `${mainnetSchema.$id}#/components/schemas/MainnetPositionExitPreview`,
  }),
  MainnetControlError: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetControlError` }),
  MainnetStrategyRequestInput: ajv.compile({
    $ref: `${mainnetSchema.$id}#/components/schemas/MainnetStrategyRequestInput`,
  }),
  MainnetStrategyPlan: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetStrategyPlan` }),
  MainnetStrategyReceipt: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetStrategyReceipt` }),
  MainnetStrategyAbandoned: ajv.compile({ $ref: `${mainnetSchema.$id}#/components/schemas/MainnetStrategyAbandoned` }),
}

// Apply one resource policy to all untrusted wire data, without duplicating DTOs.
function bounded(value: unknown, depth = 0, key?: string): boolean {
  if (depth > 12) return false
  if (typeof value === 'number') {
    // The paper fixture contract deliberately carries nanosecond timestamps.
    // They are larger than JS's exact-integer range, but remain bounded epoch
    // values and are never used as identifiers or monetary amounts. Keep the
    // strict safe-integer fence for every other numeric field.
    return (
      Number.isFinite(value) &&
      (Math.abs(value) <= Number.MAX_SAFE_INTEGER ||
        (key?.endsWith('_ns') === true && Number.isInteger(value) && Math.abs(value) <= 10_000_000_000_000_000_000))
    )
  }
  if (typeof value === 'string')
    return (
      value.length <= 1024 &&
      Array.from(value).every((character) => {
        const code = character.charCodeAt(0)
        return code >= 32 || code === 9 || code === 10 || code === 13
      })
    )
  if (Array.isArray(value)) return value.length <= 256 && value.every((item: unknown) => bounded(item, depth + 1))
  if (typeof value === 'object' && value !== null) {
    const entries = Object.entries(value)
    return (
      entries.length <= 256 &&
      entries.every(
        ([entryKey, child]) =>
          entryKey.length <= 128 &&
          !['__proto__', 'constructor', 'prototype'].includes(entryKey) &&
          bounded(child, depth + 1, entryKey),
      )
    )
  }
  return value === null || typeof value === 'boolean'
}

export function validateResponse<T extends keyof typeof validators>(
  name: T,
  value: unknown,
): value is (components['schemas'] &
  PaperComponents['schemas'] &
  TestnetComponents['schemas'] &
  MainnetComponents['schemas'] &
  DemoComponents['schemas'] &
  DshComponents['schemas'])[T] {
  return bounded(value) && validators[name](value)
}

const requestId = ajv.compile({ $ref: `${paperSchema.$id}#/components/schemas/SubmitRequest/properties/request_id` })
export function validateRequestId(value: unknown): value is string {
  return bounded(value) && requestId(value)
}
