import type * as React from 'react'
import type { PanelPayload, Translate } from './client-types.js'

type ReactSubset = Pick<typeof React, 'createElement'>

/**
 * Makes the operating boundary visible in the panel. These facts are kept
 * separate from market data so a healthy ticker cannot imply an autonomous
 * trading loop or an account that passed pre-trade checks.
 */
export function readinessPanel(react: ReactSubset) {
  const h = react.createElement
  return function ReadinessPanel({ data, t }: { data: PanelPayload | null; t: Translate }) {
    const automation = data?.automation ?? 'conversation_only'
    const backgroundLoop = data?.backgroundLoop ?? 'disabled'
    const loopEnvironment = data?.backgroundLoopEnvironment ?? 'testnet'
    const loopIntervalMs = data?.backgroundLoopIntervalMs ?? 15 * 60_000
    const lastRun = data?.backgroundLoopLastRun
    const nativeLoop =
      (data?.env === 'testnet' &&
        data.backgroundLoopEnvironment === 'testnet' &&
        data.automation === 'background_testnet_requests' &&
        data.backgroundLoopMode === 'native_testnet_requests' &&
        data.executionAuthority === 'native_testnet_owner') ||
      (data?.env === 'live' &&
        data.backgroundLoopEnvironment === 'live' &&
        data.automation === 'background_mainnet_proposals' &&
        data.backgroundLoopMode === 'native_mainnet_proposals' &&
        data.executionAuthority === 'native_mainnet_owner')
    const simulatedLoop =
      data?.env === 'testnet' &&
      (data.backgroundLoopEnvironment === 'testnet' || data.backgroundLoopEnvironment === 'internal_paper') &&
      data.automation === 'background_simulated_decisions' &&
      data.backgroundLoopMode === 'simulated_decisions_only' &&
      data.executionAuthority === 'unavailable'
    const gatePaused =
      data?.backgroundLoopReason === 'testnet_entry_gate_closed' ||
      data?.backgroundLoopReason === 'testnet_entry_gate_changed' ||
      data?.backgroundLoopReason === 'mainnet_entry_gate_closed' ||
      data?.backgroundLoopReason === 'mainnet_entry_gate_changed'
    const account = data?.accountReadiness ?? 'not_checked'
    const candidatePool = data?.aiCandidatePool
    const candidateStatus =
      candidatePool?.status === 'fresh'
        ? t('readinessCandidateFresh')
        : candidatePool?.status === 'stale'
          ? t('readinessCandidateStale')
          : t('readinessCandidateUnknown')
    const candidateObserved =
      candidatePool?.observedAt === null || candidatePool?.observedAt === undefined
        ? ''
        : ` · ${new Date(candidatePool.observedAt).toLocaleTimeString()}`
    const authorityLabel = t(
      data?.executionAuthority === 'native_mainnet_owner'
        ? 'readinessMainnetAuthority'
        : data?.env === 'live'
          ? 'mainnetApprovalBound'
          : data?.executionAuthority === 'native_testnet_owner'
            ? 'readinessNativeAuthority'
            : 'readinessUnavailable',
    )
    const accountLabel =
      account === 'zero_equity'
        ? t('readinessZeroEquity')
        : account === 'unknown'
          ? t('readinessUnknown')
          : t('readinessNotChecked')
    const loopLabels: Record<NonNullable<PanelPayload['backgroundLoop']>, string> = {
      disabled: t('readinessLoopDisabled'),
      not_configured: t('readinessLoopNotConfigured'),
      environment_rejected: t('readinessLoopEnvironmentRejected'),
      starting: t('readinessLoopStarting'),
      running: t(
        nativeLoop
          ? data?.env === 'live'
            ? 'readinessLoopRunningMainnet'
            : 'readinessLoopRunningNative'
          : simulatedLoop
            ? 'readinessLoopRunning'
            : 'readinessLoopRunningUnknown',
      ),
      idle: t('readinessLoopIdle'),
      backoff: t(
        gatePaused
          ? data?.env === 'live'
            ? 'readinessMainnetGateClosed'
            : 'readinessTestnetGateClosed'
          : data?.backgroundLoopReason === 'scheduler_owned_by_another_host'
            ? 'readinessLoopOtherHost'
            : 'readinessLoopBackoff',
      ),
      blocked: t(
        data?.backgroundLoopReason === 'scheduler_dispatch_reconciliation_required'
          ? 'readinessLoopRecovery'
          : 'readinessLoopBlocked',
      ),
      stopping: t('readinessLoopStopping'),
    }
    const environmentLabels: Record<NonNullable<PanelPayload['backgroundLoopEnvironment']>, string> = {
      testnet: t('readinessEnvironmentTestnet'),
      internal_paper: t('readinessEnvironmentInternalPaper'),
      demo: t('readinessEnvironmentDemo'),
      live: t('readinessEnvironmentLive'),
    }
    const receiptStatus =
      lastRun?.latestDecisionStatus === 'open'
        ? t('readinessDecisionOpen')
        : lastRun?.latestDecisionStatus === 'flat'
          ? t('readinessDecisionFlat')
          : lastRun?.latestDecisionStatus === 'rejected'
            ? t('readinessDecisionRejected')
            : lastRun?.latestDecisionStatus === 'uncertain'
              ? t('readinessDecisionUncertain')
              : lastRun?.latestDecisionStatus === 'queued'
                ? t('readinessStrategyQueued')
                : ''
    const lastRunText =
      lastRun === null || lastRun === undefined
        ? t('readinessNoCompletedCycle')
        : lastRun.decisionsRecorded === 0
          ? `${lastRun.outcome === 'failed' ? t('readinessCycleFailed') : t('readinessCycleCompleted')} · ${t('readinessNoDecisionReceipt')}`
          : `${lastRun.outcome === 'failed' ? t('readinessCycleFailed') : t('readinessCycleCompleted')} · ${lastRun.decisionsRecorded} · ${receiptStatus} · ${new Date(lastRun.completedAt).toLocaleString()}`
    return h(
      'section',
      { className: 'bq-card bq-readiness', style: { marginTop: '12px' }, 'aria-label': t('readinessTitle') },
      h('h2', { className: 'bq-card-title' }, t('readinessTitle')),
      h(
        'div',
        { className: 'bq-readiness-grid' },
        h(
          'div',
          null,
          h('span', { className: 'bq-meta-label' }, t('readinessAutomation')),
          h(
            'strong',
            null,
            t(
              automation === 'conversation_only'
                ? 'readinessConversationOnly'
                : automation === 'background_mainnet_proposals'
                  ? 'readinessMainnetProposals'
                  : automation === 'mainnet_owner_unavailable'
                    ? 'readinessMainnetUnavailable'
                    : automation === 'background_testnet_requests'
                      ? 'readinessTestnetRequests'
                      : 'readinessBackgroundSimulation',
            ),
          ),
        ),
        h(
          'div',
          null,
          h('span', { className: 'bq-meta-label' }, t('readinessBackground')),
          h('strong', null, loopLabels[backgroundLoop]),
        ),
        h(
          'div',
          null,
          h('span', { className: 'bq-meta-label' }, t('readinessAuthority')),
          h('strong', null, authorityLabel),
        ),
        h(
          'div',
          null,
          h('span', { className: 'bq-meta-label' }, t('readinessAccount')),
          h('strong', null, accountLabel),
        ),
        h(
          'div',
          null,
          h('span', { className: 'bq-meta-label' }, t('readinessCandidates')),
          h(
            'strong',
            null,
            `${candidateStatus} · ${candidatePool?.eligibleCount ?? 0} · ${candidatePool?.category === 'spot' ? 'Spot' : 'USDT Perp'}${candidateObserved}`,
          ),
          candidatePool?.candidates.length
            ? h(
                'span',
                { className: 'bq-meta-label' },
                `${t('readinessCandidateSymbols')}: ${candidatePool.candidates.join(', ')}`,
              )
            : null,
        ),
      ),
      h(
        'p',
        { className: 'bq-hint' },
        `${t('readinessLoopCadence')}: ${Math.round(loopIntervalMs / 60_000)} min · ${t('readinessLoopEnvironment')}: ${environmentLabels[loopEnvironment]}`,
      ),
      h('p', { className: 'bq-hint' }, `${t('readinessLastCycle')}: ${lastRunText}`),
      data?.env === 'live'
        ? null
        : h(
            'p',
            { className: 'bq-hint' },
            t(
              data?.backgroundLoopMode === 'mainnet_owner_unavailable'
                ? 'readinessMainnetHint'
                : data?.backgroundLoopMode === 'native_testnet_requests'
                  ? 'readinessNativeHint'
                  : data?.backgroundLoopMode === 'native_mainnet_proposals'
                    ? 'readinessMainnetHint'
                    : 'readinessHint',
            ),
          ),
    )
  }
}
