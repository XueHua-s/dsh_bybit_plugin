import type { Client } from 'openapi-fetch'
import type { components, paths } from './generated/paths.js'
import type { RequestOptions } from './index.js'
import { researchRequest, researchSchema, signalOptions } from './research-contract.js'
import type { ResearchResult } from './research-contract.js'

export type StrategyRef = components['schemas']['StrategyRef']
export type StrategyBacktestRequest = components['schemas']['StrategyBacktestRequest']
export type StrategyBacktestReceipt = components['schemas']['StrategyBacktestReceipt']
export type StrategyCatalog = components['schemas']['StrategyCatalog']
export type StrategyDetail = components['schemas']['StrategyDetail']
export type StrategyStudy = components['schemas']['StrategyStudy']
type StrategyDataset = StrategyStudy['dataset']
type PairDataset = components['schemas']['StrategyPairDataset']
type StrategyWindow = StrategyStudy['replays'][number]['windows'][number]
type StrategyResult<T> = ResearchResult<T>
type ResponseName = 'StrategyCatalog' | 'StrategyDetail' | 'StrategyStudy'
const identifier = /^[a-z0-9][a-z0-9._-]{0,63}$/u
const version = /^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?$/u
const datasetVersion = /^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}$/u
const backtestId = /^[0-9a-f]{64}$/u
const hourMs = 3_600_000
const pairStrategy = 'statistical_arbitrage'

export function validStrategyRef(ref: StrategyRef): boolean {
  return identifier.test(ref.strategy_id) && ref.version.length <= 64 && version.test(ref.version)
}

export function validStrategyDataset(value: string): boolean {
  return datasetVersion.test(value)
}

function validBacktestRequest(request: StrategyBacktestRequest): boolean {
  const refs = request.strategies
  return (
    validStrategyDataset(request.dataset_version) &&
    refs.length >= 1 &&
    refs.length <= 4 &&
    refs.every(validStrategyRef) &&
    new Set(refs.map(refKey)).size === refs.length
  )
}

function sameRef(left: StrategyRef, right: StrategyRef): boolean {
  return left.strategy_id === right.strategy_id && left.version === right.version
}

function refKey(ref: StrategyRef): string {
  return `${ref.strategy_id}:${ref.version}`
}

function cadenceFits(elapsed: number, steps: number, interval: number): boolean {
  return elapsed >= steps * Math.floor(interval / 2) && elapsed <= steps * interval * 2
}

function datasetPeriod(dataset: StrategyDataset): boolean {
  if ('kind' in dataset && dataset.kind === 'paired_candles') {
    return (
      dataset.symbol !== dataset.hedge_symbol &&
      dataset.dependent_data_sha256 !== dataset.hedge_data_sha256 &&
      dataset.first_bar_ms > 0 &&
      dataset.first_bar_ms % hourMs === 0 &&
      dataset.last_close_ms - dataset.first_bar_ms === dataset.candles * hourMs &&
      dataset.replay_start_ms === dataset.first_bar_ms + (128 + dataset.delay_hours) * hourMs &&
      dataset.replay_start_ms < dataset.last_close_ms - hourMs
    )
  }
  if ('kind' in dataset) {
    const elapsed = dataset.last_capture_ms - dataset.first_capture_ms
    if (dataset.first_capture_ms <= 0 || new Set(dataset.strategy_ids).size !== dataset.strategy_ids.length)
      return false
    return dataset.kind === 'passive_tape'
      ? elapsed > 0 && elapsed <= 120_000
      : cadenceFits(elapsed, dataset.samples - 1, dataset.interval_ms)
  }
  return dataset.last_close_ms - dataset.first_bar_ms === dataset.candles * hourMs && dataset.candles > 0
}

function pairWindowFits(dataset: PairDataset, window: StrategyWindow): boolean {
  const metrics = new Map(window.metrics.map(({ name, value }) => [name, value]))
  const qualified = metrics.get('pair_qualified')
  const residual = metrics.get('peak_hedge_residual_usdt')
  const probability = metrics.get('cointegration_p_value')
  const calibrationCutoff =
    (window.phase === 'walk_forward' ? window.start_ms : dataset.replay_start_ms) - dataset.delay_hours * hourMs
  return (
    window.start_ms >= dataset.replay_start_ms &&
    window.end_ms - window.start_ms === window.samples * hourMs &&
    window.end_ms < dataset.last_close_ms &&
    window.train_start_ms === calibrationCutoff - dataset.calibration_bars * hourMs &&
    window.train_end_ms === calibrationCutoff &&
    typeof qualified === 'boolean' &&
    window.signal_ready_samples === (qualified ? window.samples : 0) &&
    ((probability === null && !qualified) ||
      (typeof probability === 'number' && probability >= 0 && probability <= (qualified ? 0.1 : 1))) &&
    typeof residual === 'number' &&
    residual >= 0 &&
    typeof metrics.get('terminal_imbalance') === 'boolean'
  )
}

function windowFits(dataset: StrategyDataset, window: StrategyWindow): boolean {
  if ('kind' in dataset) {
    if (dataset.kind === 'paired_candles') return pairWindowFits(dataset, window)
    const inScope =
      window.start_ms >= dataset.first_capture_ms &&
      window.end_ms <= dataset.last_capture_ms &&
      window.train_start_ms === null &&
      window.train_end_ms === null
    if (dataset.kind === 'passive_tape')
      return (
        inScope &&
        window.end_ms > window.start_ms &&
        window.samples >= 2 &&
        window.signal_ready_samples === window.samples
      )
    const executable = window.metrics.find(({ name }) => name === 'executable_samples')?.value
    return (
      inScope &&
      cadenceFits(window.end_ms - window.start_ms, window.samples, dataset.interval_ms) &&
      typeof executable === 'number' &&
      Number.isInteger(executable) &&
      executable >= 0 &&
      executable <= window.signal_ready_samples
    )
  }
  return (
    window.start_ms >= dataset.first_bar_ms &&
    window.end_ms < dataset.last_close_ms &&
    window.end_ms - window.start_ms === window.samples * hourMs &&
    (window.phase === 'walk_forward'
      ? window.train_start_ms !== null &&
        window.train_end_ms !== null &&
        window.train_start_ms < window.train_end_ms &&
        window.train_end_ms < window.start_ms
      : window.train_start_ms === null && window.train_end_ms === null)
  )
}

function validStudy(study: StrategyStudy, expected: readonly StrategyRef[], dataset: string): boolean {
  if (
    study.research_only !== true ||
    study.deployment_eligible !== false ||
    !datasetPeriod(study.dataset) ||
    study.dataset.dataset_version !== dataset ||
    study.replays.length !== expected.length
  )
    return false
  const reference = study.replays[0]?.windows ?? []
  const lastFoldEnd = reference.at(-2)?.end_ms
  const archive = study.dataset
  if ('kind' in archive) {
    const native = reference.at(-1)
    const paired = archive.kind === 'paired_candles'
    const first = paired ? archive.replay_start_ms : archive.first_capture_ms
    const last = paired ? archive.last_close_ms - hourMs : archive.last_capture_ms
    const samples = paired
      ? (last - first) / hourMs
      : archive.kind === 'passive_tape'
        ? archive.depth_records
        : archive.samples - 1
    if (
      native?.start_ms !== first ||
      native.end_ms !== last ||
      native.samples !== samples ||
      reference.slice(0, -1).reduce((sum, window) => sum + window.samples, 0) !== native.samples ||
      !expected.every((ref) => archive.strategy_ids.some((id) => id === ref.strategy_id))
    )
      return false
  } else if (expected.some((ref) => ref.strategy_id === pairStrategy)) {
    return false
  }
  return study.replays.every((replay, i) => {
    const ref = expected[i]
    if (
      ref === undefined ||
      !sameRef(replay, ref) ||
      replay.windows.length !== reference.length ||
      replay.metrics_code_sha256 !== study.replays[0]?.metrics_code_sha256 ||
      replay.implementation_sha256 !== study.replays[0]?.implementation_sha256
    )
      return false
    return replay.windows.every((window, j) => {
      const base = reference[j]
      const phase =
        j === 0 ? 'backtest' : j === 1 ? 'out_of_sample' : j === reference.length - 1 ? 'native' : 'walk_forward'
      const expectedStart = j === reference.length - 1 ? reference[0]?.start_ms : reference[j - 1]?.end_ms
      return (
        base !== undefined &&
        window.phase === phase &&
        window.start_ms === base.start_ms &&
        window.end_ms === base.end_ms &&
        window.samples === base.samples &&
        (expectedStart === undefined || window.start_ms === expectedStart) &&
        (phase !== 'native' || window.end_ms === lastFoldEnd) &&
        window.samples > 0 &&
        windowFits(archive, window) &&
        window.signal_ready_samples <= window.samples &&
        window.metrics.length > 0 &&
        new Set(window.metrics.map((metric) => metric.name)).size === window.metrics.length
      )
    })
  })
}

export function createStrategyApi(client: Client<paths>) {
  const invalid = { ok: false, code: 'invalid_request' } as const
  return {
    catalog(options: RequestOptions = {}): Promise<StrategyResult<StrategyCatalog>> {
      return researchRequest(
        'StrategyCatalog',
        () => client.GET('/api/v1/research/strategies', options.signal === undefined ? {} : { signal: options.signal }),
        (data) =>
          data.datasets.every(
            (dataset) =>
              datasetPeriod(dataset) &&
              (!('kind' in dataset) ||
                dataset.strategy_ids.every((id) =>
                  data.strategies.some(
                    (ref) =>
                      ref.strategy_id === id &&
                      ref.timeframes.includes(dataset.kind === 'paired_candles' ? '1h' : '1s'),
                  ),
                )),
          ) &&
          new Set(data.datasets.map((dataset) => dataset.dataset_version)).size === data.datasets.length &&
          new Set(data.strategies.map(refKey)).size === data.strategies.length,
      )
    },
    detail(ref: StrategyRef, options: RequestOptions = {}): Promise<StrategyResult<StrategyDetail>> {
      if (!validStrategyRef(ref)) return Promise.resolve(invalid)
      return researchRequest(
        'StrategyDetail',
        () =>
          client.GET('/api/v1/research/strategies/{strategy_id}/{version}', {
            params: { path: ref },
            ...(options.signal === undefined ? {} : { signal: options.signal }),
          }),
        (data) => sameRef(data, ref),
      )
    },
    performance(
      dataset: string,
      ref: StrategyRef,
      options: RequestOptions = {},
    ): Promise<StrategyResult<StrategyStudy>> {
      if (!validStrategyDataset(dataset) || !validStrategyRef(ref)) return Promise.resolve(invalid)
      return researchRequest(
        'StrategyStudy',
        () =>
          client.GET('/api/v1/research/strategy-performance/{dataset_version}/{strategy_id}/{version}', {
            params: { path: { dataset_version: dataset, ...ref } },
            ...(options.signal === undefined ? {} : { signal: options.signal }),
          }),
        (data) => validStudy(data, [ref], dataset),
      )
    },
    run(request: StrategyBacktestRequest, options: RequestOptions = {}): Promise<StrategyResult<StrategyStudy>> {
      if (!validBacktestRequest(request)) return Promise.resolve(invalid)
      return researchRequest(
        'StrategyStudy',
        () =>
          client.POST('/api/v1/research/strategy-backtests', {
            body: request,
            ...(options.signal === undefined ? {} : { signal: options.signal }),
          }),
        (data) => validStudy(data, request.strategies, request.dataset_version),
      )
    },
    recordBacktest(
      request: StrategyBacktestRequest,
      options: RequestOptions = {},
    ): Promise<StrategyResult<StrategyBacktestReceipt>> {
      if (!validBacktestRequest(request)) return Promise.resolve(invalid)
      return researchRequest(
        'StrategyBacktestReceipt',
        () => client.POST('/api/v1/backtests', { body: request, ...signalOptions(options) }),
        (data) => validStudy(data.study, request.strategies, request.dataset_version),
      )
    },
    backtest(id: string, options: RequestOptions = {}): Promise<StrategyResult<StrategyBacktestReceipt>> {
      if (!backtestId.test(id)) return Promise.resolve(invalid)
      return researchRequest(
        'StrategyBacktestReceipt',
        () => client.GET('/api/v1/backtests/{id}', { params: { path: { id } }, ...signalOptions(options) }),
        (data) =>
          data.id === id &&
          new Set(data.study.replays.map(refKey)).size === data.study.replays.length &&
          validStudy(data.study, data.study.replays, data.study.dataset.dataset_version),
      )
    },
  }
}

export type StrategyApi = ReturnType<typeof createStrategyApi>

export function strategyResponseShape(name: ResponseName): Record<string, unknown> {
  return researchSchema(name)
}
