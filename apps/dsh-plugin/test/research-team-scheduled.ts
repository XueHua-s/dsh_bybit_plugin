import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import type { ScheduledResearchReview } from '@bybit-quant/quant-api-client'
import { retainVerifiedFollowUp, type VerifiedFollowUpEvidence } from '../dist/lib/research-follow-up-evidence.js'
import { assessFollowUp, readFollowUpResult } from '../dist/lib/research-follow-up-result.js'
import { readResearchFollowUp, scheduledFollowUpOptions } from '../dist/lib/research-follow-up.js'
import { readForecastComparison, record, scheduledForecastError } from '../dist/lib/research-team-contract.js'
import {
  agentsObserved,
  directory,
  mount,
  networkRequests,
  request,
  setScheduledReviews,
  waitForTerminal,
} from './research-team-fixture.ts'
import { FOLLOW_UP_REASON, VERIFIED_IMPLICATION } from './research-team-scheduled-submission.ts'

export async function checkScheduledResearch(): Promise<void> {
  const decimalWindow = (model: string, baseline: string, samples = 2) => ({
    forecast: { mae_bps: model, samples: 2 },
    training_mean_baseline: { mae_bps: baseline, samples },
  })
  const precise = scheduledForecastError(decimalWindow('59.10000000000000000001', '59.10000000000000000002'))
  assert.equal(precise.relation, 'lower')
  assert.deepEqual(readForecastComparison(precise), precise)
  assert.throws(() => readForecastComparison({ ...precise, relation: 'equal' }), /invalid_research_forecast/u)
  assert.equal(scheduledForecastError(decimalWindow('59.1', '59.100')).relation, 'equal')
  assert.throws(() => scheduledForecastError(decimalWindow('59', '60', 3)), /invalid_research_forecast/u)
  assert.throws(() => scheduledForecastError(decimalWindow('-1', '60')), /invalid_research_forecast/u)

  const now = Date.now()
  const retained: ScheduledResearchReview = {
    symbol: request.symbol,
    schedule_sha256: 'a'.repeat(64),
    model_version_sha256: 'b'.repeat(64),
    evidence_sha256: 'c'.repeat(64),
    window_end_ms: now - 4 * 3_600_000,
    ready_at_ms: now - 2_000,
    recorded_at_ms: now - 1_000,
    valid_until_ms: now + 3_598_000,
    state: 'degraded',
    forecast: { samples: 36, mae_bps: '39', mse_bps2: '502' },
    training_mean_baseline: { samples: 36, mae_bps: '29', mse_bps2: '403' },
    replay_net_return: -0.02,
    baseline_net_return: -0.01,
    replay_max_drawdown: 0.02,
    triggered_checks: ['forecast_error'],
    testnet_feedback: {
      start_ms: now - 5 * 3_600_000,
      observations_sha256: 'f'.repeat(64),
      coverage: 'complete',
      covered_ms: 3_600_000,
      gap_count: 0,
      unattributed_closures: 0,
      total_cohorts: 1,
      cohorts: [
        {
          strategy: { strategy_id: 'sma_cross', version: '0.1.0' },
          evaluation_ref: `sha256:${'e'.repeat(64)}`,
          opening_regime: 'trend_up',
          closed_positions: 2,
          prior_closed_positions: 2,
          net_return_bps: '-10',
          prior_net_return_bps: '30',
          change_bps: '-40',
          net_pnl_usdt: '-0.2',
          fees_usdt: '0.08',
          funding_usdt: '-0.2',
          worst_sampled_position_drawdown_usdt: '0.04',
          mean_position_entry_slippage_bps: '0.05',
          stability: 'deteriorating',
        },
      ],
    },
  }
  const hour = 3_600_000
  const forecast = {
    option_id: 1,
    check: {
      kind: 'forecast',
      not_before_end_ms: (Math.ceil(retained.ready_at_ms / hour) + 36) * hour,
      paired_samples: 36,
      model_version_sha256: retained.model_version_sha256,
      target_mae_relation: 'lower',
    },
  }
  const cohort = {
    option_id: 2,
    check: {
      kind: 'cohort_return',
      not_before_end_ms: retained.window_end_ms + hour,
      coverage: 'complete',
      window_ms: hour,
      strategy_id: 'sma_cross',
      version: '0.1.0',
      evaluation_ref: `sha256:${'e'.repeat(64)}`,
      opening_regime: 'trend_up',
      minimum_closed_positions: 2,
      minimum_net_return_bps: '30',
    },
  }
  const coverage = {
    option_id: 2,
    check: {
      kind: 'signed_coverage',
      not_before_end_ms: retained.window_end_ms + hour,
      coverage: 'complete',
      minimum_attributed_closures: 1,
    },
  }
  assert.deepEqual(scheduledFollowUpOptions(retained), [forecast, cohort])
  assert.deepEqual(scheduledFollowUpOptions({ ...retained, testnet_feedback: null }), [forecast, coverage])
  assert.ok(retained.testnet_feedback)
  for (const update of [{ coverage: 'partial' } as const, { gap_count: 1 }, { unattributed_closures: 1 }]) {
    const partial: ScheduledResearchReview = {
      ...retained,
      testnet_feedback: { ...retained.testnet_feedback, ...update },
    }
    assert.deepEqual(scheduledFollowUpOptions(partial), [forecast, coverage])
  }
  const group = retained.testnet_feedback.cohorts[0]!
  const stable = {
    ...retained,
    testnet_feedback: { ...retained.testnet_feedback, cohorts: [{ ...group, stability: 'within_tolerance' as const }] },
  }
  assert.deepEqual(scheduledFollowUpOptions(stable), [
    forecast,
    { ...cohort, check: { ...cohort.check, minimum_net_return_bps: '-10' } },
  ])
  const chosenCohort = { ...cohort, reason: FOLLOW_UP_REASON }
  const chosenForecast = readResearchFollowUp({ ...forecast, reason: FOLLOW_UP_REASON }, retained.window_end_ms)
  const chosenCoverage = readResearchFollowUp({ ...coverage, reason: FOLLOW_UP_REASON }, retained.window_end_ms)
  assert.deepEqual(readResearchFollowUp(chosenCohort, retained.window_end_ms), chosenCohort)
  assert.throws(
    () =>
      readResearchFollowUp(
        { ...chosenCohort, check: { ...cohort.check, window_ms: 2 * hour } },
        retained.window_end_ms,
      ),
    /invalid_research_follow_up/u,
  )
  const futureEnd = chosenForecast.check.not_before_end_ms
  const futureNow = futureEnd + 2 * hour
  const futureForecast = {
    ...retained,
    window_end_ms: futureEnd,
    ready_at_ms: futureEnd + hour,
    recorded_at_ms: futureNow,
    valid_until_ms: futureNow + hour,
    forecast: { ...retained.forecast, mae_bps: '29.00000000000000000001' },
  }
  const forecastResult = assessFollowUp(futureForecast, chosenForecast, futureNow)
  assert.ok(forecastResult)
  assert.equal(forecastResult.outcome, 'not_met')
  assert.deepEqual(readFollowUpResult(forecastResult, chosenForecast), forecastResult)
  assert.throws(
    () => readFollowUpResult({ ...forecastResult, outcome: 'met' }, chosenForecast),
    /invalid_follow_up_result/u,
  )
  const pendingForecasts: ScheduledResearchReview[] = [
    { ...futureForecast, window_end_ms: futureEnd - hour },
    { ...futureForecast, valid_until_ms: futureNow - 1 },
    { ...futureForecast, recorded_at_ms: futureNow + 1 },
    { ...futureForecast, model_version_sha256: 'd'.repeat(64) },
    {
      ...futureForecast,
      forecast: { ...futureForecast.forecast, samples: 37 },
      training_mean_baseline: { ...retained.training_mean_baseline, samples: 37 },
    },
  ]
  for (const observed of pendingForecasts) assert.equal(assessFollowUp(observed, chosenForecast, futureNow), undefined)

  const currentFeedback = { ...retained.testnet_feedback, start_ms: retained.window_end_ms }
  const nextCohort = {
    ...retained,
    window_end_ms: retained.window_end_ms + hour,
    testnet_feedback: { ...currentFeedback, cohorts: [{ ...group, net_return_bps: '30.000000000000000001' }] },
  }
  const chosenReturns = readResearchFollowUp(chosenCohort, retained.window_end_ms)
  assert.equal(assessFollowUp(nextCohort, chosenReturns, now)?.outcome, 'met')
  assert.equal(assessFollowUp(nextCohort, chosenCoverage, now)?.outcome, 'met')
  const emptyCoverage = { ...nextCohort, testnet_feedback: { ...currentFeedback, cohorts: [], total_cohorts: 0 } }
  assert.equal(assessFollowUp(emptyCoverage, chosenCoverage, now)?.outcome, 'not_met')
  assert.equal(
    assessFollowUp(
      { ...emptyCoverage, testnet_feedback: { ...emptyCoverage.testnet_feedback, total_cohorts: 1 } },
      chosenCoverage,
      now,
    ),
    undefined,
  )
  const incomplete = {
    ...nextCohort,
    testnet_feedback: { ...nextCohort.testnet_feedback, coverage: 'partial' as const },
  }
  assert.equal(assessFollowUp(incomplete, chosenCoverage, now), undefined)
  assert.equal(assessFollowUp(incomplete, chosenReturns, now), undefined)
  for (const changes of [
    { closed_positions: 1 },
    { evaluation_ref: `sha256:${'9'.repeat(64)}` },
    { net_return_bps: null },
    { opening_regime: 'trend_down' as const },
    { strategy: { ...group.strategy, version: '0.2.0' } },
  ]) {
    const observed = { ...nextCohort, testnet_feedback: { ...currentFeedback, cohorts: [{ ...group, ...changes }] } }
    assert.equal(assessFollowUp(observed, chosenReturns, now), undefined)
  }
  const scheduleState = join(directory, 'scheduled', 'state.json')
  const options = { aiScheduledReviewEnabled: true, stateFile: scheduleState }
  const feedRequest = 'GET http://127.0.0.1:8765/api/v1/research/scheduled-reviews'
  const readCount = () => networkRequests.filter((entry) => entry === feedRequest).length
  async function waitForFeed(previous: number) {
    for (let attempt = 0; attempt < 100 && readCount() <= previous; attempt += 1) await delay(10)
    assert.ok(readCount() > previous)
  }
  async function scheduledResult(candidate: ReturnType<typeof mount>, evidenceSha256?: string) {
    for (let attempt = 0; attempt < 100; attempt += 1) {
      const { job } = (await candidate.panel()).body
      if (
        job !== null &&
        (evidenceSha256 === undefined || record(record(job).trigger).evidenceSha256 === evidenceSha256)
      )
        return waitForTerminal(candidate.call, record(job).jobId)
      await delay(10)
    }
    assert.fail('scheduled research job was not claimed')
  }

  let previousReads = readCount()
  const beforeScheduled = agentsObserved.length
  setScheduledReviews([{ ...retained, valid_until_ms: now - 1 }])
  const staleHost = mount(options)
  try {
    await waitForFeed(previousReads)
    assert.equal((await staleHost.panel()).body.job, null)
    assert.equal(agentsObserved.length, beforeScheduled)
  } finally {
    await staleHost.dispose()
  }

  setScheduledReviews([retained])
  const periodic = mount(options)
  let scheduledId: unknown
  try {
    const result = await scheduledResult(periodic)
    scheduledId = result.jobId
    assert.equal(result.state, 'completed')
    assert.equal(result.prompt_version, 'research-team-scheduled-v6')
    assert.equal(record(result.proposal).direction, 'flat')
    assert.ok(Array.isArray(result.reports))
    const report = result.reports.map(record).find(({ role }) => role === 'strategy')
    assert.equal(report?.scheduled_review_sha256, retained.evidence_sha256)
    const expectedComparison = { samples: 36, model_mae_bps: '39', baseline_mae_bps: '29', relation: 'higher' }
    assert.deepEqual(report?.forecast_comparison, expectedComparison)
    assert.deepEqual(report?.research_follow_up, chosenCohort)
    assert.equal(report?.reviewed_follow_up, undefined)
    const panel = record((await periodic.panel()).body.job)
    assert.ok(Array.isArray(panel.roles))
    const displayedStrategy = panel.roles.map(record).find(({ role }) => role === 'strategy')
    assert.deepEqual(record(displayedStrategy?.report).forecast_comparison, expectedComparison)
    assert.deepEqual(record(displayedStrategy?.report).research_follow_up, chosenCohort)
    const receiptPath = join(directory, 'scheduled', 'research-team', `${String(scheduledId)}.terminal.json`)
    const saved = readFileSync(receiptPath, 'utf8')
    const envelope = record(JSON.parse(saved))
    try {
      for (const version of [3, 4]) {
        const legacyDocument = JSON.stringify({
          ...record(JSON.parse(String(envelope.document))),
          prompt_version: `research-team-scheduled-v${version}`,
          reports: result.reports.map((value: unknown) => ({
            ...record(value),
            ...(version === 3 ? { forecast_comparison: undefined } : {}),
            research_follow_up: undefined,
          })),
        })
        const legacyEnvelope = {
          ...envelope,
          document: legacyDocument,
          sha256: createHash('sha256').update(legacyDocument).digest('hex'),
        }
        writeFileSync(receiptPath, JSON.stringify(legacyEnvelope))
        const legacy = record((await periodic.panel()).body.job)
        assert.ok(Array.isArray(legacy.roles))
        const legacyStrategy = record(legacy.roles.map(record).find(({ role }) => role === 'strategy')?.report)
        assert.deepEqual(legacyStrategy.forecast_comparison, version === 3 ? undefined : expectedComparison)
        assert.equal(legacyStrategy.research_follow_up, undefined)
      }
    } finally {
      writeFileSync(receiptPath, saved)
    }
    assert.deepEqual(panel.trigger, {
      scheduleSha256: retained.schedule_sha256,
      evidenceSha256: retained.evidence_sha256,
      windowEndMs: retained.window_end_ms,
    })
    assert.equal(agentsObserved.length - beforeScheduled, 8)
  } finally {
    await periodic.dispose()
  }

  previousReads = readCount()
  const duplicate = mount(options)
  try {
    await waitForFeed(previousReads)
    assert.equal(agentsObserved.length - beforeScheduled, 8)
    assert.equal(record((await duplicate.panel()).body.job).jobId, scheduledId)
  } finally {
    await duplicate.dispose()
  }
  setScheduledReviews([{ ...retained, evidence_sha256: 'd'.repeat(64), testnet_feedback: null }])
  const replacement = mount(options)
  try {
    for (
      let attempt = 0;
      attempt < 100 && record((await replacement.panel()).body.job).jobId === scheduledId;
      attempt += 1
    )
      await delay(10)
    const next = await scheduledResult(replacement)
    assert.notEqual(next.jobId, scheduledId)
    assert.equal(agentsObserved.length - beforeScheduled, 16)
    assert.equal(record(next.trigger).evidenceSha256, 'd'.repeat(64))
    assert.ok(Array.isArray(next.reports))
    const strategy = next.reports.map(record).find(({ role }) => role === 'strategy')
    assert.deepEqual(strategy?.research_follow_up, { ...forecast, reason: FOLLOW_UP_REASON })
    assert.equal(
      (await replacement.call('quant_get_research_team', { jobId: scheduledId })).follow_up_result,
      undefined,
    )
  } finally {
    await replacement.dispose()
    setScheduledReviews([])
  }

  const qualifying = {
    ...nextCohort,
    evidence_sha256: '6'.repeat(64),
    recorded_at_ms: Date.now(),
    testnet_feedback: { ...currentFeedback, cohorts: [{ ...group, net_return_bps: '29.999999999999999999' }] },
  }
  previousReads = readCount()
  setScheduledReviews([{ ...qualifying, schedule_sha256: '8'.repeat(64) }])
  const otherSchedule = mount(options, false)
  try {
    await waitForFeed(previousReads)
    assert.equal(
      (await otherSchedule.call('quant_get_research_team', { jobId: scheduledId })).follow_up_result,
      undefined,
    )
  } finally {
    await otherSchedule.dispose()
  }
  setScheduledReviews([qualifying])
  const resultHost = mount(options, false)
  const concurrent = mount(options, false)
  let sealed: unknown
  try {
    let updated: Record<string, unknown> | undefined
    for (let attempt = 0; attempt < 100; attempt += 1) {
      updated = await resultHost.call('quant_get_research_team', { jobId: scheduledId })
      if (updated.follow_up_result !== undefined) break
      await delay(10)
    }
    const result = record(updated?.follow_up_result)
    assert.equal(result.outcome, 'not_met')
    assert.equal(result.observed_evidence_sha256, qualifying.evidence_sha256)
    assert.deepEqual(result.observation, {
      kind: 'cohort_return',
      closed_positions: 2,
      net_return_bps: '29.999999999999999999',
    })
    assert.deepEqual(record((await resultHost.panel(`?job=${String(scheduledId)}`)).body.job).follow_up_result, result)
    assert.equal(agentsObserved.length - beforeScheduled, 16)
    sealed = result
    const resultPath = join(directory, 'scheduled', 'research-team', `${String(scheduledId)}.follow-up.json`)
    const original = readFileSync(resultPath)
    writeFileSync(resultPath, '{}')
    try {
      const archived = await resultHost.call('quant_get_research_team', { jobId: scheduledId })
      assert.equal(archived.state, 'completed')
      assert.deepEqual(archived.follow_up_result, { outcome: 'unavailable' })
    } finally {
      writeFileSync(resultPath, original)
    }
  } finally {
    await Promise.all([resultHost.dispose(), concurrent.dispose()])
  }
  previousReads = readCount()
  const nextEvidence = '7'.repeat(64)
  setScheduledReviews([
    {
      ...qualifying,
      evidence_sha256: nextEvidence,
      window_end_ms: qualifying.window_end_ms + hour,
      recorded_at_ms: Date.now(),
      testnet_feedback: { ...qualifying.testnet_feedback, start_ms: qualifying.window_end_ms },
    },
  ])
  const restart = mount(options)
  try {
    await waitForFeed(previousReads)
    assert.deepEqual((await restart.call('quant_get_research_team', { jobId: scheduledId })).follow_up_result, sealed)
    const nextResearch = await scheduledResult(restart, nextEvidence)
    const envelope = record(
      JSON.parse(
        readFileSync(join(directory, 'scheduled', 'research-team', `${String(scheduledId)}.follow-up.json`), 'utf8'),
      ),
    )
    const citation = {
      source_job_id: scheduledId,
      result_record_sha256: envelope.sha256,
      observed_evidence_sha256: qualifying.evidence_sha256,
      outcome: 'not_met',
      implication: VERIFIED_IMPLICATION,
    }
    assert.ok(Array.isArray(nextResearch.reports))
    const strategy = nextResearch.reports.map(record).find(({ role }) => role === 'strategy')
    assert.deepEqual(strategy?.reviewed_follow_up, citation)
    assert.deepEqual(record((await restart.panel()).body.job).state, 'completed')
    assert.ok(Array.isArray(nextResearch.verified_follow_ups))
    assert.equal(nextResearch.verified_follow_ups.length, 1)
    assert.deepEqual(record(nextResearch.verified_follow_ups[0]).result, sealed)
    assert.equal(record(nextResearch.proposal).direction, 'flat')
  } finally {
    await restart.dispose()
    setScheduledReviews([])
  }
  const foreignEvidence = '5'.repeat(64)
  setScheduledReviews([{ ...qualifying, schedule_sha256: '2'.repeat(64), evidence_sha256: foreignEvidence }])
  const foreignResearch = mount(options)
  try {
    const completed = await scheduledResult(foreignResearch, foreignEvidence)
    assert.equal(completed.verified_follow_ups, undefined)
    assert.ok(Array.isArray(completed.reports))
    assert.equal(completed.reports.map(record).find(({ role }) => role === 'strategy')?.reviewed_follow_up, undefined)
  } finally {
    await foreignResearch.dispose()
    setScheduledReviews([])
  }
  const olderEvidence = '4'.repeat(64)
  setScheduledReviews([{ ...retained, evidence_sha256: olderEvidence }])
  const olderResearch = mount(options)
  try {
    assert.equal((await scheduledResult(olderResearch, olderEvidence)).verified_follow_ups, undefined)
  } finally {
    await olderResearch.dispose()
    setScheduledReviews([])
  }

  const observed = readFollowUpResult(sealed, chosenReturns)
  const ranked: VerifiedFollowUpEvidence[] = [1, 2, 3, 4, 5].map((index) => ({
    citation: {
      source_job_id: String(scheduledId),
      result_record_sha256: String(index).repeat(64),
      observed_evidence_sha256: String(index).repeat(64),
      outcome: observed.outcome,
    },
    plan_evidence_sha256: retained.evidence_sha256,
    plan_window_end_ms: retained.window_end_ms + index,
    check: chosenReturns.check,
    result: {
      ...observed,
      observed_evidence_sha256: String(index).repeat(64),
      observed_window_end_ms: observed.observed_window_end_ms + index,
    },
  }))
  const olderCopy = { ...ranked[4]!, plan_window_end_ms: retained.window_end_ms }
  const reverse = [...ranked].reverse()
  for (const candidates of [
    [olderCopy, ...ranked],
    [...reverse, olderCopy],
  ]) {
    const kept: VerifiedFollowUpEvidence[] = []
    for (const entry of candidates) retainVerifiedFollowUp(kept, entry)
    assert.deepEqual(kept, [ranked[4], ranked[3], ranked[2]])
  }
  console.log(
    'ok scheduled reviews seal qualified follow-up results and preserve them across duplicate polls and restarts',
  )
}
