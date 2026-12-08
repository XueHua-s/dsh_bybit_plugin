import type * as React from 'react'
import type { MainnetOwnerStatus } from '@bybit-quant/quant-api-client'
import type { createMainnetObserver } from './lib/engine-mainnet.js'
import { observationHook, type ObservationView } from './client-observation.ts'
import type { Translate } from './client-types.js'

type Observation = Awaited<ReturnType<ReturnType<typeof createMainnetObserver>['status']>>
const statusLabels: Record<Exclude<ObservationView<MainnetOwnerStatus>['phase'], 'observed'>, string> = {
  initial: 'mainnetStatusInitial',
  checking: 'loading',
  disabled: 'mainnetStatusDisabled',
  unavailable: 'mainnetStatusUnavailable',
  stale: 'mainnetStatusStale',
}
const nativeLabels: Record<NonNullable<MainnetOwnerStatus['native_state']>, string> = {
  disabled: 'mainnetNativeDisabled',
  protected: 'mainnetProtected',
  starting: 'mainnetNativeStarting',
  connected: 'mainnetNativeConnected',
  stopping: 'mainnetNativeStopping',
  failed: 'mainnetNativeFailed',
}
const exitLabels: Record<NonNullable<NonNullable<MainnetOwnerStatus['position_exit']>['command_state']>, string> = {
  admitted: 'mainnetExitPending',
  ready: 'mainnetExitPending',
  dispatching: 'mainnetExitPending',
  accepted: 'mainnetExitPending',
  risk_rejected: 'mainnetExitRejected',
  rejected: 'mainnetExitRejected',
  partially_filled: 'mainnetExitPartial',
  filled: 'mainnetExitFilled',
  cancelled: 'mainnetExitCancelled',
  reconciliation_required: 'mainnetExitReconciling',
}
type LatestProposal = NonNullable<NonNullable<MainnetOwnerStatus['strategy_activity']>['latest']>
const proposalLabels: Record<LatestProposal['recorded_outcome'], string> = {
  queued: 'readinessStrategyQueued',
  evaluating: 'mainnetProposalEvaluating',
  refused: 'mainnetExitRejected',
  risk_rejected: 'mainnetProposalRiskVeto',
  handed_off: 'mainnetProposalHandedOff',
  uncertain: 'readinessDecisionUncertain',
  reconciliation_pending: 'mainnetExitReconciling',
  existing: 'mainnetProposalRecovered',
}
const proposalCommandLabels = {
  ...exitLabels,
  accepted: 'mainnetProposalAccepted',
  risk_rejected: 'mainnetProposalRiskVeto',
}
const freshForMs = 15_000

function decodeMainnetStatus(value: unknown, _scope: undefined, now: number) {
  // The authenticated Host validates the generated owner contract before returning it.
  const observed = value as Observation
  if (!observed.ok) {
    return { phase: observed.code === 'mainnet_observation_disabled' ? 'disabled' : 'unavailable' } as const
  }
  const data = observed.data
  if (
    data.environment !== 'mainnet' ||
    typeof data.order_submission_allowed !== 'boolean' ||
    data.protected !== !data.order_submission_allowed
  )
    return { phase: 'unavailable' } as const
  const grantDeadline = data.order_submission_allowed ? (data.authorized_until_ms ?? now) : Infinity
  const exitDeadline =
    data.position_exit?.command_state === null && data.position_exit.expires_at_ms > now
      ? data.position_exit.expires_at_ms
      : Infinity
  return { phase: 'observed', data, expiresAt: Math.min(now + freshForMs, grantDeadline, exitDeadline) } as const
}

export function mainnetPanel(react: Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>) {
  const h = react.createElement
  const useObservation = observationHook(react)
  return function MainnetPanel({ t }: { t: Translate }) {
    const { state, check } = useObservation('mainnet', undefined, decodeMainnetStatus)
    const data = state.phase === 'observed' ? state.data : null
    const exit = data?.position_exit
    const emergency = data?.emergency
    const activity = data?.strategy_activity
    const proposal = activity?.latest
    const metric = (key: string, value: string | number) =>
      h('div', { key }, h('span', { className: 'bq-meta-label' }, t(key)), h('strong', null, value))
    return h(
      'section',
      { className: 'bq-card bq-readiness', style: { marginTop: '12px' }, 'aria-label': t('mainnetTitle') },
      h('h2', { className: 'bq-card-title' }, t('mainnetTitle')),
      h(
        'p',
        { role: 'status' },
        t(
          state.phase === 'observed'
            ? state.data.order_submission_allowed
              ? 'mainnetEntryAllowed'
              : 'mainnetProtected'
            : statusLabels[state.phase],
        ),
      ),
      data
        ? h(
            'div',
            { className: 'bq-readiness-grid' },
            metric('mainnetPrivate', t(data.private_stream_healthy ? 'mainnetNativeConnected' : 'mainnetNoConnection')),
            metric(
              'mainnetReconciliation',
              t(
                data.reconciliation_failed
                  ? 'mainnetReconciliationFailed'
                  : data.reconciliation_complete
                    ? 'mainnetReconciled'
                    : 'mainnetAwaitingReconciliation',
              ),
            ),
            data.reconciliation_age_ms == null
              ? null
              : metric('mainnetReconciliationAge', `${(data.reconciliation_age_ms / 1000).toFixed(1)} s`),
            metric('mainnetNative', t(nativeLabels[data.native_state ?? 'disabled'])),
            metric(
              'mainnetQueues',
              `${data.queued_events} / ${data.native_market_queue ?? '—'} / ${data.native_execution_event_queue ?? '—'}`,
            ),
            activity == null ? null : metric('mainnetProposalQueue', activity.queue_depth),
            activity == null ? null : metric('mainnetRiskVetoes', activity.risk_vetoes),
            proposal == null
              ? null
              : metric(
                  'mainnetLatestProposal',
                  `${proposal.strategy_id} · ${proposal.strategy_version} · ${t(
                    proposal.command_state == null
                      ? proposalLabels[proposal.recorded_outcome]
                      : proposalCommandLabels[proposal.command_state],
                  )}`,
                ),
            proposal?.age_ms == null ? null : metric('mainnetProposalAge', `${(proposal.age_ms / 1000).toFixed(1)} s`),
            metric('mainnetReconnects', data.reconnects),
            metric(
              'mainnetResources',
              `${data.process_cpu_percent.toFixed(1)}% / ${(data.process_peak_rss_bytes / 1048576).toFixed(1)} MiB`,
            ),
            data.native_acceptance_latency_ms == null
              ? null
              : metric('mainnetLatency', `${data.native_acceptance_latency_ms.toFixed(1)} ms`),
            emergency == null
              ? null
              : metric(
                  'mainnetCancelProgress',
                  `${emergency.pending_orders} / ${emergency.claimed_pending} / ${emergency.outside_orders ?? '—'}`,
                ),
          )
        : null,
      exit == null
        ? null
        : h(
            'div',
            { className: 'bq-ai-last' },
            h('span', { className: 'bq-meta-label' }, t('mainnetLastExit')),
            h(
              'div',
              null,
              `${exit.symbol} · ${t(
                exit.command_state === null
                  ? exit.expires_at_ms > Date.now()
                    ? 'mainnetExitPending'
                    : 'mainnetExitExpired'
                  : exitLabels[exit.command_state],
              )}`,
              exit.filled_quantity === null ? null : ` · ${t('mainnetExitQuantity')} ${exit.filled_quantity}`,
            ),
            h('code', { style: { overflowWrap: 'anywhere' } }, exit.request_id),
          ),
      h(
        'button',
        { type: 'button', className: 'bq-button', disabled: state.phase === 'checking', onClick: check },
        t('mainnetCheck'),
      ),
    )
  }
}
