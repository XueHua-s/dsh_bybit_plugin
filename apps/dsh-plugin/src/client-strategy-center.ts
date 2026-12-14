import type * as React from 'react'
import type { StrategyCandidateList, StrategyStudy, TestnetStrategyHistory } from '@bybit-quant/quant-api-client'
import { strategyExecutionDetails } from './client-strategy-execution.ts'
import { strategyPerformancePanel } from './client-strategy-performance.ts'
import { datasetLabel, labelRef, pct, strategyReplays, strategyTable, timestamp } from './client-strategy-replays.ts'
import type { Translate } from './client-types.js'
import {
  STRATEGY_CENTER_PATH,
  STRATEGY_REPLAY_PATH,
  type StrategyIndex,
  type StrategySection,
  type StrategyVersionView,
} from './strategy-center-contract.ts'

type Runtime = Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>
type Result = StrategyIndex | StrategyVersionView

async function request<T>(path: string, signal: AbortSignal, run = false): Promise<T> {
  const response = await fetch(path, {
    cache: 'no-store',
    credentials: 'same-origin',
    redirect: 'error',
    headers: { accept: 'application/json', ...(run ? { 'x-bybit-quant-action': 'run-replay' } : {}) },
    ...(run ? { method: 'POST' } : {}),
    signal: AbortSignal.any([signal, AbortSignal.timeout(19_000)]),
  })
  if (!response.ok) throw new Error('strategy_center_unavailable')
  return (await response.json()) as T
}

export function strategyCenter(react: Runtime) {
  const h = react.createElement
  const ExecutionDetails = strategyExecutionDetails(react, request)
  const Performance = strategyPerformancePanel(react, request)
  const table = strategyTable.bind(null, h)
  const sectionError = <T>(result: StrategySection<T>, t: Translate) =>
    h(
      'p',
      { className: 'bq-empty' },
      t(!result.ok && result.code === 'disabled' ? 'strategyOwnerDisabled' : 'strategyUnavailable'),
    )
  function candidateRows(result: StrategySection<StrategyCandidateList>, t: Translate) {
    if (!result.ok) return sectionError(result, t)
    if (result.data.items.length === 0) return h('p', { className: 'bq-empty' }, t('strategyNoCandidates'))
    return h(
      'ul',
      { className: 'bq-research-roles' },
      result.data.items.map(({ report_sha256, created_at_ms, summary }) =>
        h(
          'li',
          { key: report_sha256 },
          h('strong', null, labelRef(summary.base_strategy)),
          h(
            'p',
            { className: 'bq-meta-label' },
            `${summary.dataset.dataset_version} · ${timestamp(created_at_ms)} UTC · ${t('strategyCandidatePending')}`,
          ),
          h('p', null, summary.configuration.map((item) => `${item.name} = ${String(item.value)}`).join(' · ')),
          h('p', { className: 'bq-meta-label' }, t('strategyCandidateEvidence')),
          h('code', null, report_sha256),
        ),
      ),
    )
  }

  function operatorSelections(result: StrategyIndex['activations'], history: TestnetStrategyHistory, t: Translate) {
    const current =
      result?.ok === true &&
      result.data.session_id === history.session_id &&
      result.data.generation === history.generation &&
      result.data.entry_revision === history.entry_revision
        ? result.data.active
        : null
    const rows = current?.flatMap((item) =>
      item.strategy === null || item.expires_at_ms <= Date.now()
        ? []
        : [{ key: item.symbol, values: [item.symbol, labelRef(item.strategy), timestamp(item.expires_at_ms)] }],
    )
    return h(
      'div',
      null,
      h('h3', null, t('strategyPinned')),
      rows === undefined
        ? h('p', { className: 'bq-empty' }, t('strategyUnavailable'))
        : rows.length === 0
          ? h('p', { className: 'bq-empty' }, t('strategyAutomatic'))
          : table(t('strategyPinned'), [t('colSymbol'), t('strategyVersion'), t('strategyPinnedUntil')], rows),
    )
  }

  function nativeHistory(result: StrategyIndex['native'], activations: StrategyIndex['activations'], t: Translate) {
    if (!result.ok) return sectionError(result, t)
    const history = result.data
    const selected = history.strategy_grant_active
      ? history.transitions.find(
          (item) => item.generation === history.generation && item.entry_revision === history.entry_revision,
        )
      : undefined
    const weights = (label: string, plan: TestnetStrategyHistory['transitions'][number]['initial']) =>
      h(
        'div',
        null,
        h('p', { className: 'bq-meta-label' }, `${t(label)} · ${timestamp(plan.as_of_ms)} UTC`),
        table(
          t(label),
          [
            'colSymbol',
            'strategyVersion',
            'strategySelectionReason',
            'strategyCurrentWeight',
            'strategyTargetWeight',
          ].map(t),
          plan.targets.map((target) => {
            const applied = target.adjustment
            const reasons = [target.selection_reason]
            if (applied != null) {
              reasons.push(t(`strategyAdjustment_${applied.reason}`))
              if (applied.reason === 'applied') reasons.push(pct(applied.increase_scale_bps / 10_000))
              if (applied.parameter_variant != null)
                reasons.push(`${t('strategyParameterReview')} ${applied.parameter_variant.revision}`)
            }
            return {
              key: target.symbol,
              values: [
                target.symbol,
                target.strategy === null ? t('strategyAbstain') : labelRef(target.strategy),
                reasons.join(' · '),
                pct(target.current_exposure),
                pct(target.target_exposure),
              ],
            }
          }),
        ),
      )
    return h(
      'div',
      { className: 'bq-account-table' },
      h('h3', null, `${t('strategyAuthorized')} · ${t('envTestnet')}`),
      history.strategy_grant_active
        ? table(
            t('strategyAuthorized'),
            [t('colSymbol'), t('strategyVersion')],
            history.authorized.map((row) => ({
              key: `${row.symbol}:${labelRef(row)}`,
              values: [row.symbol, labelRef(row)],
            })),
          )
        : h('p', { className: 'bq-empty' }, t('strategyGrantInactive')),
      history.strategy_grant_active ? operatorSelections(activations, history, t) : null,
      h(Performance, { initialSymbol: history.transitions[0]?.initial.targets[0]?.symbol ?? 'BTCUSDT', t }),
      !history.strategy_grant_active
        ? null
        : h(
            'div',
            null,
            h('h3', null, t('strategyLatestSelection')),
            selected === undefined
              ? h('p', { className: 'bq-empty' }, t('strategyNoSelection'))
              : h(
                  'div',
                  null,
                  h('p', { className: 'bq-meta-label' }, t(`strategyOutcome_${selected.receipt.outcome}`)),
                  weights(
                    selected.reversal === null ? 'strategyInitialPlan' : 'strategyReviewPlan',
                    selected.reversal ?? selected.initial,
                  ),
                ),
          ),
      h('h3', null, t('strategyTransitions')),
      history.transitions.length === 0
        ? h('p', { className: 'bq-empty' }, t('strategyNoTransitions'))
        : history.transitions.map((item) =>
            h(
              'details',
              { key: item.receipt.request_id },
              h(
                'summary',
                null,
                `${timestamp(item.initial.as_of_ms)} UTC · ${item.initial.targets.map((row) => row.symbol).join(', ')} · ${t(`strategyOutcome_${item.receipt.outcome}`)}`,
              ),
              h(
                'p',
                { className: 'bq-meta-label bq-research-identity' },
                `${item.receipt.request_id} · ${t('strategyOrderState')} · ${item.receipt.command_state ?? t('strategyNoOrder')}`,
                item.receipt.reverse_entry?.command_state == null
                  ? null
                  : ` → ${item.receipt.reverse_entry.command_state}`,
                item.receipt.reason === null ? null : ` · ${item.receipt.reason}`,
              ),
              weights('strategyInitialPlan', item.initial),
              item.reversal === null ? null : weights('strategyReviewPlan', item.reversal),
              item.receipt.command_id === null && item.receipt.reverse_entry?.command_id == null
                ? null
                : h(ExecutionDetails, { requestId: item.receipt.request_id, t }),
            ),
          ),
    )
  }

  function replay(result: StrategySection<StrategyStudy>, t: Translate) {
    if (!result.ok)
      return result.code === 'not_found'
        ? h('p', { className: 'bq-empty' }, t('strategyNotMeasured'))
        : sectionError(result, t)
    return strategyReplays(h, result.data, t)
  }

  return function StrategyCenter({ t }: { t: Translate }) {
    const [open, setOpen] = react.useState(false)
    const [refresh, setRefresh] = react.useState(0)
    const [index, setIndex] = react.useState<StrategyIndex | 'error' | null>(null)
    const [selection, select] = react.useState('')
    const [dataset, selectDataset] = react.useState('')
    const [version, setVersion] = react.useState<{ key: string; data: StrategyVersionView | null } | null>(null)
    const [comparison, setComparison] = react.useState<{ key: string; report: StrategySection<StrategyStudy> } | null>(
      null,
    )
    const [runner] = react.useState<{ current: AbortController | null }>({ current: null })
    const [runStatus, setRunStatus] = react.useState<'running' | 'conflict' | 'error' | null>(null)
    const catalog = index !== null && index !== 'error' && index.catalog.ok ? index.catalog.data : null
    const chosen = catalog?.strategies.find((item) => labelRef(item) === selection)
    const id = chosen?.strategy_id
    const tag = chosen?.version
    const venueOnly = chosen !== undefined && !chosen.timeframes.includes('1h')
    const pairOnly = id === 'statistical_arbitrage'
    const archives = (catalog?.datasets ?? []).filter((item) =>
      'kind' in item
        ? item.strategy_ids.some((candidate) => candidate === id)
        : chosen !== undefined && !venueOnly && !pairOnly,
    )
    const selectedArchive = archives.find((item) => item.dataset_version === dataset)
    const replayDataset = selectedArchive?.dataset_version ?? ''
    const peer =
      selectedArchive !== undefined && 'kind' in selectedArchive && selectedArchive.kind === 'passive_tape'
        ? catalog?.strategies.find(
            (ref) =>
              ref.strategy_id !== id && selectedArchive.strategy_ids.some((candidate) => candidate === ref.strategy_id),
          )
        : undefined
    const versionKey = `${id ?? ''}|${tag ?? ''}|${replayDataset}|${refresh}`
    const comparisonKey = `${id}|${tag}|${replayDataset}|${selectedArchive?.archive_bytes_sha256}|${selectedArchive?.assumptions_sha256}|${peer?.version}`

    react.useEffect(() => {
      if (!open) return
      const controller = new AbortController()
      let timer: ReturnType<typeof setTimeout> | undefined
      async function refreshIndex() {
        try {
          const result = await request<Result>(STRATEGY_CENTER_PATH, controller.signal)
          if (!controller.signal.aborted) setIndex(result.view === 'index' ? result : 'error')
        } catch {
          if (!controller.signal.aborted) setIndex('error')
        }
        if (!controller.signal.aborted) timer = setTimeout(() => void refreshIndex(), 8_000)
      }
      void refreshIndex()
      return () => {
        controller.abort()
        clearTimeout(timer)
      }
    }, [open, refresh])

    react.useEffect(() => {
      if (!open || id === undefined || tag === undefined) return
      const controller = new AbortController()
      const params = new URLSearchParams({ strategy_id: id, version: tag })
      if (replayDataset !== '') params.set('dataset_version', replayDataset)
      void request<Result>(`${STRATEGY_CENTER_PATH}?${params}`, controller.signal)
        .then((result) => {
          if (controller.signal.aborted) return
          const matches =
            result.view === 'version' &&
            result.strategy.strategy_id === id &&
            result.strategy.version === tag &&
            result.dataset === (replayDataset || null)
          setVersion({ key: versionKey, data: matches ? result : null })
        })
        .catch(() => {
          if (!controller.signal.aborted) setVersion({ key: versionKey, data: null })
        })
      return () => controller.abort()
    }, [open, id, tag, replayDataset, versionKey])

    react.useEffect(() => {
      setRunStatus(null)
      return () => {
        runner.current?.abort()
        runner.current = null
      }
    }, [open, comparisonKey, runner])

    async function runReplay() {
      if (!open || id === undefined || tag === undefined || replayDataset === '' || runner.current !== null) return
      const controller = new AbortController()
      runner.current = controller
      setRunStatus('running')
      const params = new URLSearchParams({ strategy_id: id, version: tag, dataset_version: replayDataset })
      const expected = [{ strategy_id: id, version: tag }]
      if (peer !== undefined) {
        params.set('compare_id', peer.strategy_id)
        params.set('compare_version', peer.version)
        expected.push(peer)
      }
      try {
        const result = await request<StrategySection<StrategyStudy>>(
          `${STRATEGY_REPLAY_PATH}?${params}`,
          controller.signal,
          true,
        )
        if (controller.signal.aborted) return
        if (
          result.ok &&
          result.data.dataset.dataset_version === replayDataset &&
          result.data.dataset.archive_bytes_sha256 === selectedArchive?.archive_bytes_sha256 &&
          result.data.dataset.assumptions_sha256 === selectedArchive?.assumptions_sha256 &&
          result.data.replays.length === expected.length &&
          result.data.replays.every(
            (ref, index) =>
              ref.strategy_id === expected[index]?.strategy_id && ref.version === expected[index]?.version,
          )
        ) {
          setRunStatus(null)
          if (peer === undefined) setRefresh((value) => value + 1)
          else setComparison({ key: comparisonKey, report: result })
        } else setRunStatus(!result.ok && result.code === 'conflict' ? 'conflict' : 'error')
      } catch {
        if (!controller.signal.aborted) setRunStatus('error')
      } finally {
        if (runner.current === controller) runner.current = null
      }
    }

    const shown = version?.key === versionKey ? version : null
    const detail = shown?.data?.detail
    const report = comparison?.key === comparisonKey ? comparison.report : shown?.data?.report
    const options = { className: 'bq-input' }
    return h(
      'details',
      {
        id: 'bybit-quant-strategy',
        className: 'bq-card bq-strategy-center',
        onToggle: (event: React.SyntheticEvent<HTMLDetailsElement>) => setOpen(event.currentTarget.open),
      },
      h('summary', { className: 'bq-instrument-title' }, t('strategyCenter')),
      h(
        'div',
        { className: 'bq-research-form' },
        h(
          'button',
          {
            className: 'bq-button',
            type: 'button',
            onClick: () => {
              setIndex(null)
              setRefresh((value) => value + 1)
            },
          },
          t('strategyReload'),
        ),
      ),
      index === null || index === 'error'
        ? h('p', { role: 'status', className: 'bq-meta-label' }, t(index === null ? 'loading' : 'strategyUnavailable'))
        : h(
            'div',
            { className: 'bq-account-table' },
            h('h3', null, t('strategyCatalog')),
            catalog === null
              ? sectionError(index.catalog, t)
              : catalog.strategies.length === 0
                ? h('p', null, t('strategyNoCatalog'))
                : h(
                    'div',
                    null,
                    h(
                      'div',
                      { className: 'bq-research-form' },
                      h(
                        'label',
                        { className: 'bq-field' },
                        h('span', { className: 'bq-label' }, t('strategyVersion')),
                        h(
                          'select',
                          {
                            ...options,
                            value: selection,
                            onChange: (event: React.ChangeEvent<HTMLSelectElement>) => select(event.target.value),
                          },
                          h('option', { value: '' }, t('strategyChoose')),
                          catalog.strategies.map((item) =>
                            h(
                              'option',
                              { key: labelRef(item), value: labelRef(item) },
                              `${item.name} · ${labelRef(item)}`,
                            ),
                          ),
                        ),
                      ),
                      h(
                        'label',
                        { className: 'bq-field' },
                        h('span', { className: 'bq-label' }, t('strategyDataset')),
                        h(
                          'select',
                          {
                            ...options,
                            value: replayDataset,
                            disabled: archives.length === 0,
                            onChange: (event: React.ChangeEvent<HTMLSelectElement>) =>
                              selectDataset(event.target.value),
                          },
                          h(
                            'option',
                            { value: '' },
                            t(
                              archives.length === 0 && venueOnly
                                ? 'strategyMarketEventInputs'
                                : archives.length === 0 && chosen !== undefined
                                  ? 'strategyNoDataset'
                                  : 'strategyChooseDataset',
                            ),
                          ),
                          archives.map((item) =>
                            h(
                              'option',
                              { key: item.dataset_version, value: item.dataset_version },
                              'kind' in item && item.kind === 'passive_tape'
                                ? `${datasetLabel(item)} · ${t('strategyPassiveTape')}`
                                : datasetLabel(item),
                            ),
                          ),
                        ),
                      ),
                      replayDataset === ''
                        ? null
                        : h(
                            'button',
                            {
                              className: 'bq-button',
                              type: 'button',
                              disabled: runStatus === 'running',
                              onClick: () => void runReplay(),
                            },
                            t(
                              runStatus === 'running'
                                ? 'strategyRunning'
                                : peer === undefined
                                  ? 'strategyRun'
                                  : 'strategyComparePassive',
                            ),
                          ),
                    ),
                    runStatus === 'conflict' || runStatus === 'error'
                      ? h('p', { role: 'status' }, t(runStatus === 'conflict' ? 'strategyBusy' : 'strategyUnavailable'))
                      : null,
                    chosen === undefined
                      ? null
                      : shown === null || detail === undefined
                        ? h('p', { role: 'status' }, t(shown === null ? 'loading' : 'strategyUnavailable'))
                        : !detail.ok
                          ? sectionError(detail, t)
                          : h(
                              'div',
                              null,
                              h(
                                'p',
                                { className: 'bq-meta-label' },
                                `${t('strategyStatus')} ${detail.data.current_status} · ${t('strategyValidation')} ${detail.data.validation_status} · ${detail.data.license}`,
                              ),
                              h(
                                'p',
                                null,
                                `${t('strategyDefaults')} · ${detail.data.defaults.map((item) => `${item.name} = ${String(item.value)}`).join(' · ')}`,
                              ),
                              report == null
                                ? null
                                : h('div', null, h('h3', null, t('strategyReport')), replay(report, t)),
                            ),
                  ),
            nativeHistory(index.native, index.activations, t),
            h('h3', null, t('strategyCandidates')),
            candidateRows(index.candidates, t),
          ),
    )
  }
}
