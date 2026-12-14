import assert from 'node:assert/strict'
import { checkRepositoryEvidenceUi } from './client-repository-evidence.ts'
import { enResearch, zhResearch } from '../src/client-research-strings.ts'
import { createRequire } from 'node:module'
import { researchPanel } from '../src/client-research.ts'
import type { ResearchPanelJob } from '../src/research-panel-contract.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const t = (key: string) => enResearch[key as keyof typeof enResearch] ?? key
const { renderToStaticMarkup } = createRequire(import.meta.url)('react-dom/server') as {
  renderToStaticMarkup(node: unknown): string
}
const originalFetch = globalThis.fetch
const first = '394156cd-99e4-4832-bd76-79366904f281'
const second = '114156cd-99e4-4832-bd76-79366904f281'
const now = Date.now()
const job: ResearchPanelJob = {
  jobId: first,
  state: 'running',
  startedAt: now - 6000,
  reason: null,
  instrument: { category: 'linear', symbol: 'BTCUSDT' },
  model: { provider: 'fixture', model: 'selected' },
  roles: [{ role: 'market', phase: 'running', report: null }],
  proposal: null,
}
const view = browserStatusHarness((runtime) => {
  const Component = researchPanel(runtime)
  return () => Component({ t })
}, enResearch.researchLatest)

try {
  function event(type: string, name: string, ...args: unknown[]) {
    const target = view.inspect().find((node) => node.type === type)
    const handler = target?.props[name] as ((...values: unknown[]) => void) | undefined
    assert.ok(handler)
    handler(...args)
    view.render()
  }

  assert.equal(view.requests.length, 0)
  event('details', 'onToggle', { currentTarget: { open: true } })
  const latest = view.requests[0]!
  assert.equal(latest.input, '/api/bybit-quant/research-team')
  latest.respond({ ok: true, environment: 'testnet', job })
  await view.settle()
  assert.ok(view.summary().includes('Market analysis') && view.summary().includes('fixture / selected'))
  assert.ok(view.summary().includes('Running') && !view.summary().includes('Research proposal'))

  event('input', 'onChange', { target: { value: first } })
  event('form', 'onSubmit', { preventDefault() {} })
  const pending = view.requests.at(-1)!
  assert.equal(pending.input, `/api/bybit-quant/research-team?job=${first}`)
  event('input', 'onChange', { target: { value: second } })
  event('form', 'onSubmit', { preventDefault() {} })
  assert.equal(pending.init.signal?.aborted, true)
  pending.respond({ ok: true, environment: 'testnet', job })
  const archive = view.requests.at(-1)!
  const marker = '<script>fixture report</script>'
  archive.respond({
    ok: true,
    environment: 'testnet',
    job: {
      ...job,
      jobId: second,
      state: 'completed',
      thesis_review: {
        frozen: {
          version: 'research-thesis-v1',
          frozen_at_ms: now,
          proposal_sha256: 'a'.repeat(64),
          evidence_sha256: 'b'.repeat(64),
          evidence_ids: [`market:${'c'.repeat(64)}`],
        },
        challenge: {
          proposal_sha256: 'a'.repeat(64),
          evidence_sha256: 'b'.repeat(64),
          counter_case: marker,
          evidence_ids: [`market:${'c'.repeat(64)}`],
          criterion: {
            metric: 'price_return_bps',
            comparator: 'lte',
            threshold_bps: -50,
            horizon_hours: 1,
            due_at_ms: now + 3600000,
            observe_until_ms: now + 3900000,
          },
        },
        outcome: 'invalidated',
        observation: {
          source_job_id: first,
          snapshot_sha256: 'd'.repeat(64),
          observed_at_ms: now + 3600001,
          reference_price: 100,
          observed_price: 99,
          price_return_bps: -100,
          cash_return_bps: 0,
          passive_long_gross_return_bps: -100,
          hypothetical_proposal_gross_return_bps: -5,
          actual_costs_bps: null,
          actual_strategy_net_return_bps: null,
        },
      },
      follow_up_result: {
        outcome: 'met',
        observed_evidence_sha256: '9'.repeat(64),
        observed_window_end_ms: now + 49 * 3_600_000,
        observed_recorded_at_ms: now + 53 * 3_600_000,
        checked_at_ms: now + 53 * 3_600_000,
        observation: {
          kind: 'forecast',
          comparison: { samples: 47, model_mae_bps: '52.2', baseline_mae_bps: '53.9', relation: 'lower' },
        },
      },
      roles: [
        {
          role: 'bull',
          phase: 'complete',
          report: { role: 'bull', stance: 'bullish', summary: marker, limitations: [], evidence_refs: ['market'] },
        },
        {
          role: 'strategy',
          phase: 'complete',
          report: {
            role: 'strategy',
            stance: 'neutral',
            summary: 'Compare the same sample window.',
            limitations: [],
            evidence_refs: ['strategy'],
            reviewed_follow_up: {
              source_job_id: first,
              result_record_sha256: '8'.repeat(64),
              observed_evidence_sha256: '9'.repeat(64),
              outcome: 'met',
              implication: 'Check whether the advantage persists in another independent window.',
            },
            forecast_comparison: {
              samples: 47,
              model_mae_bps: '59.2698735',
              baseline_mae_bps: '59.6682312',
              relation: 'lower',
            },
            research_follow_up: {
              option_id: 1,
              check: {
                kind: 'forecast',
                not_before_end_ms: now + 48 * 3_600_000,
                model_version_sha256: '1'.repeat(64),
                paired_samples: 47,
                target_mae_relation: 'lower',
              },
              reason: 'Verify the error comparison on new forecasts.',
            },
          },
        },
      ],
      proposal: {
        direction: 'flat',
        strategy_id: null,
        target_exposure: 0,
        confidence: 0.6,
        reasoning_summary: 'Conflicting evidence',
        risk_summary: 'Flat exposure',
        expiry: now - 1,
        data_timestamp: now - 300000,
      },
    },
  })
  await view.settle()
  assert.ok(view.summary().includes('Independent thesis challenge') && view.summary().includes('≤ -50 bps'))
  assert.ok(
    view.summary().includes('Price invalidation criterion triggered') &&
      view.summary().includes('strategy net returns are unknown'),
  )
  assert.ok(view.inspect().some((node) => node.props.title === 'a'.repeat(64)))
  assert.ok(view.summary().includes('Bull case') && view.summary().includes(marker))
  assert.equal(
    view.summary().split(enResearch.researchActivityUnknownCounts).length - 1,
    1,
    'a completed legacy job shows one unknown-count note across accepted reports and challenge',
  )
  assert.ok(view.summary().includes('Mean absolute forecast error') && view.summary().includes('47 paired forecasts'))
  assert.ok(view.summary().includes('Follow-up research check') && view.summary().includes('Earliest window end'))
  assert.ok(view.summary().includes('Model MAE below the training-mean baseline'))
  assert.ok(view.summary().includes('Verified and met') && view.summary().includes('53.9 bps'))
  assert.ok(view.summary().includes('Cited follow-up result') && view.summary().includes('View original check'))
  assert.ok(view.inspect().some((node) => node.props.title === '9'.repeat(64)))
  assert.ok(view.inspect().some((node) => node.props.title === '59.2698735'))
  assert.ok(
    view.summary().includes('Expired') &&
      view.summary().includes('Conflicting evidence') &&
      !view.summary().includes(first),
  )
  assert.ok(
    !view.inspect().some((node) => node.type === 'script' || Object.hasOwn(node.props, 'dangerouslySetInnerHTML')),
  )
  const originalCheck = view.inspect().find((node) => node.type === 'button' && node.props.title === '8'.repeat(64))
  const openOriginal = originalCheck?.props.onClick as (() => void) | undefined
  assert.ok(openOriginal)
  openOriginal()
  view.render()
  assert.equal(view.requests.at(-1)?.input, `/api/bybit-quant/research-team?job=${first}`)
  event('details', 'onToggle', { currentTarget: { open: false } })
  assert.equal(archive.init.signal?.aborted, true)
  console.log(
    'ok research dashboard: active roles, older job lookup, expired advisory evidence, text rendering and disposal',
  )
} finally {
  view.unmount()
  globalThis.fetch = originalFetch
}

for (const language of [enResearch, zhResearch]) {
  const translate = (key: string) => language[key as keyof typeof language] ?? key
  const card = browserStatusHarness((runtime) => {
    const Component = researchPanel(runtime)
    return () => Component({ t: translate })
  }, language.researchLatest)
  try {
    const details = card.inspect().find((node) => node.type === 'details')!
    ;(details.props.onToggle as (event: unknown) => void)({ currentTarget: { open: true } })
    card.render()
    card.requests[0]!.respond({
      ok: true,
      environment: 'testnet',
      job: {
        ...job,
        state: 'failed',
        reason: 'analyst_evidence_incomplete',
        roles: [
          {
            role: 'market',
            phase: 'complete',
            report: null,
            activity: {
              role: 'market',
              phase: 'complete',
              turns: 1,
              submissions: 1,
              accepted: 1,
              rejected: 0,
              capped: false,
            },
          },
          {
            role: 'bull',
            phase: 'attempted',
            report: null,
            activity: {
              role: 'bull',
              phase: 'attempted',
              turns: 1,
              submissions: 2,
              accepted: 0,
              rejected: 2,
              capped: false,
            },
          },
          {
            role: 'risk',
            phase: 'not_started',
            report: null,
            activity: {
              role: 'risk',
              phase: 'not_started',
              turns: 0,
              submissions: 0,
              accepted: 0,
              rejected: 0,
              capped: false,
            },
          },
          {
            role: 'sentiment',
            phase: 'attempted',
            report: null,
            activity: {
              role: 'sentiment',
              phase: 'attempted',
              turns: 1,
              submissions: 0,
              accepted: 0,
              rejected: 0,
              capped: false,
            },
          },
          { role: 'strategy', phase: 'missing', report: null },
          { role: 'technical', phase: 'complete', report: null },
        ],
        challenge_activity: {
          role: 'challenge',
          phase: 'not_started',
          turns: 0,
          submissions: 0,
          accepted: 0,
          rejected: 0,
          capped: false,
        },
      },
    })
    await card.settle()
    for (const expected of [
      language.researchStage_complete,
      language.researchStage_attempted,
      language.researchStage_not_started,
      language.researchStage_unknown,
      language.researchActivityUnknownCounts,
      language.researchActivityNoSubmission,
      `${language.researchActivitySubmissions} 2`,
      `${language.researchActivityRejected} 2`,
    ])
      assert.ok(card.summary().includes(expected), expected)
    const firstRole = card.inspect().find((node) => node.type === 'li')!
    assert.ok(
      !renderToStaticMarkup(firstRole).includes(language.researchActivitySubmissions),
      'ordinary accepted role has no redundant counts',
    )
    assert.ok(
      !card.summary().includes(language.researchStage_missing),
      'legacy missing cannot imply an unobserved attempt',
    )
    assert.equal(card.summary().split(language.researchActivityUnknownCounts).length - 1, 1)
    assert.ok(
      !card
        .inspect()
        .filter((node) => node.type === 'h3')
        .some((node) => renderToStaticMarkup(node).includes(language.researchProposal)),
    )
  } finally {
    card.unmount()
    globalThis.fetch = originalFetch
  }
}
console.log(
  'ok bilingual activity: accepted, attempted/rejected or silent, never started, legacy unknown, no extra first-pass counters',
)
for (const language of [enResearch, zhResearch]) {
  const proposal = {
    direction: 'long',
    strategy_id: 'sma_cross',
    target_exposure: 0.1,
    confidence: 0.5,
    reasoning_summary: 'Synthetic retained portfolio reasoning',
    risk_summary: 'Synthetic bounded risk',
    expiry: now - 1,
    data_timestamp: now - 300001,
  } as const
  for (const state of ['running', 'failed', 'unsealed', 'completed'] as const) {
    for (const hasDraft of [false, true]) {
      const translate = (key: string) => language[key as keyof typeof language] ?? key
      const card = browserStatusHarness((runtime) => {
        const Component = researchPanel(runtime)
        return () => Component({ t: translate })
      }, language.researchLatest)
      try {
        const details = card.inspect().find((node) => node.type === 'details')!
        ;(details.props.onToggle as (event: unknown) => void)({ currentTarget: { open: true } })
        card.render()
        card.requests[0]!.respond({
          ok: true,
          environment: 'testnet',
          job: {
            ...job,
            state,
            // Also reject the old inconsistent response shape as a final card on unfinished jobs.
            proposal: hasDraft ? proposal : null,
            provisional_proposal: hasDraft ? proposal : null,
          },
        })
        await card.settle()
        const headings = card
          .inspect()
          .filter((node) => node.type === 'h3')
          .map(renderToStaticMarkup)
          .join(' ')
        const isFinal = hasDraft && state === 'completed'
        const isDraft = hasDraft && state !== 'completed'
        assert.equal(headings.includes(language.researchProposal), isFinal)
        assert.equal(headings.includes(language.researchProvisionalProposal), isDraft)
        assert.equal(card.summary().includes(language.researchNoFinalProposal), !isFinal)
        if (hasDraft) assert.ok(headings.includes(language.researchExpired), 'historical expiry is never renewed')
        if (isDraft) {
          assert.ok(
            card
              .summary()
              .includes(state === 'running' ? language.researchDraftReviewPending : language.researchDraftUnfinished),
          )
          assert.ok(headings.includes(language.researchDraftReason))
        }
      } finally {
        card.unmount()
        globalThis.fetch = originalFetch
      }
    }
  }
}
console.log(
  'ok bilingual final/draft cards: 16 state/presence cases, missing final, retained expired draft and inconsistent unfinished proposal',
)
await checkRepositoryEvidenceUi()
