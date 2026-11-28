import type {
  StrategyCandidateList,
  StrategyCatalog,
  StrategyDetail,
  StrategyRef,
  StrategyStudy,
  TestnetStrategyHistory,
} from '@bybit-quant/quant-api-client'

export const STRATEGY_CENTER_PATH = '/api/bybit-quant/strategy-center'
export const STRATEGY_REPLAY_PATH = `${STRATEGY_CENTER_PATH}/replay`

export type StrategySection<T> =
  | { ok: true; data: T }
  | { ok: false; code: 'unavailable' | 'disabled' | 'not_found' | 'conflict' }

export type StrategyIndex = {
  view: 'index'
  catalog: StrategySection<StrategyCatalog>
  candidates: StrategySection<StrategyCandidateList>
  native: StrategySection<TestnetStrategyHistory>
}

export type StrategyVersionView = {
  view: 'version'
  strategy: StrategyRef
  dataset: string | null
  detail: StrategySection<StrategyDetail>
  report: StrategySection<StrategyStudy> | null
}
