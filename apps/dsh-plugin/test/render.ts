/**
 * Render test for the panel: server-renders the real components with real React
 * and a realistic snapshot, so a data-dependent crash (a bad table, a chart
 * division by zero, a missing field) fails here instead of blanking the slot in
 * the browser.
 *
 * React19 is a plugin build/test dependency; missing runtime fails this test.
 * BQ_REACT_MODULES optionally selects a different installed runtime directory.
 * SSR does not run effects: engine and native paper remain honestly unqueried.
 */
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { join } from 'node:path'
import {
  assertDefined,
  installBundleLoader,
  type ClientSnapshot,
  type LoadedBundle,
  type PluginContext,
  type Registration,
  type ReactRuntime,
} from './client-fixtures.ts'

import { snapshot } from './render-snapshot.ts'

const modules = process.env.BQ_REACT_MODULES
const require = createRequire(modules === undefined ? import.meta.url : join(modules, 'noop.js'))
const React = require('react') as ReactRuntime
const { renderToStaticMarkup } = require('react-dom/server') as { renderToStaticMarkup(node: unknown): string }

let loaded: LoadedBundle | undefined
installBundleLoader((bundle) => {
  loaded = bundle
})
// The bundle is generated JavaScript and is exercised through its declared test contract.
// @ts-expect-error generated client bundle intentionally has no declaration file
await import('../dist/client.js')

assertDefined(loaded, 'client bundle did not register with the module loader')
const plugin = loaded.factory((specifier) => {
  if (specifier !== 'react') throw new Error(`unexpected module ${specifier}`)
  return React
})

const registrations: Registration[] = []
let dictionaries: { zh: Record<string, string>; en: Record<string, string> } | undefined
const context: PluginContext = {
  effect: (factory) => {
    factory()
  },
  locale: {
    register: (namespace, values) => {
      if (namespace === 'bybitQuant') dictionaries = values
      return () => {}
    },
    bind: () => (key) => key,
  },
  slots: {
    inject: (_key, factory) => factory(),
    register: (options, component) => {
      registrations.push({ options, component })
      return () => {}
    },
  },
}
plugin.apply(context)

const main = registrations.find((entry) => entry.options.name === 'main')
assertDefined(main, 'main panel was not registered')
const Panel = main.component

/** Render the panel with one injected snapshot. */
function render(initial: ClientSnapshot, translate = testTranslate): string {
  return renderToStaticMarkup(
    React.createElement(Panel, {
      t: translate,
      initial,
    }),
  )
}

function testTranslate(key: string): string {
  return (
    {
      writesUnavailable: 'Exchange writes unavailable',
      systemDetails: 'System and runtime status',
      readinessTitle: 'Operating boundary',
      readinessConversationOnly: 'Conversation-triggered only',
      readinessBackgroundSimulation: 'Background simulated decisions',
      readinessNotRunning: 'Not running',
      readinessLoopDisabled: 'Disabled (default)',
      readinessLoopNotConfigured: 'Agent service not configured',
      readinessLoopEnvironmentRejected: 'Environment rejects background loop',
      readinessLoopStarting: 'Starting Agent',
      readinessLoopRunning: 'AI decision cycle (simulated only)',
      readinessLoopBackoff: 'Backing off after failure',
      readinessLoopBlocked: 'Stopped after repeated failures',
      readinessLoopStopping: 'Stopping',
      readinessLoopIdle: 'Waiting for next cycle',
      readinessLoopCadence: 'Cycle interval',
      readinessLoopEnvironment: 'Loop environment',
      readinessLastCycle: 'Last cycle receipt',
      readinessNoCompletedCycle: 'No completed cycle yet',
      readinessCycleCompleted: 'Cycle completed',
      readinessCycleFailed: 'Cycle failed',
      readinessNoDecisionReceipt: 'No decision write receipt (does not prove abstention)',
      readinessDecisionOpen: 'Simulated position opened',
      readinessDecisionFlat: 'Simulated position closed',
      readinessDecisionRejected: 'Rejected by risk gate and recorded',
      readinessDecisionUncertain: 'Outcome uncertain; background loop stopped',
      readinessEnvironmentTestnet: 'Bybit Testnet',
      readinessEnvironmentInternalPaper: 'Internal paper',
      readinessEnvironmentDemo: 'Bybit Demo (rejected)',
      readinessEnvironmentLive: 'Mainnet (rejected)',
      readinessAuthority: 'Execution authority',
      readinessUnavailable: 'Exchange writes unavailable (executor not implemented)',
      readinessUnknown: 'Unknown',
      readinessHint:
        'The background loop is disabled by default. When enabled, it records simulated decisions only and never submits exchange orders. The latest cycle receipt reports whether the simulated journal was written; no receipt is not the same as abstention. Account state, reconciliation, execution, and recovery are incomplete.',
      marketView: 'Market view (display only)',
      symbol: 'Chart symbol',
      category: 'Chart market',
      interval: 'Chart candle interval',
      viewFiltersHint:
        'These controls only change displayed market data and candles. They do not affect AI trading decisions. The AI independently chooses whether to trade, the symbol, direction, size, exits, and holding horizon.',
      aiTitle: 'AI simulated decisions',
      aiSub: 'Simulated track only; no exchange orders are submitted',
      aiEquity: 'AI simulated equity',
    }[key] ?? key
  )
}

// Exercise the installed Client's real main slot and registered bilingual dictionaries.
assertDefined(dictionaries, 'client dictionaries were not registered')
for (const language of [dictionaries.en, dictionaries.zh]) {
  const translate = (key: string) => language[key] ?? key
  for (const [marketSource, label] of [
    ['bybit_public_mainnet', 'marketSourceMainnet'],
    ['bybit_public_testnet', 'marketSourceTestnet'],
    [undefined, 'marketSourceUnknown'],
    ['https://custom.invalid/?synthetic_private_context=1', 'marketSourceUnknown'],
  ] as const) {
    const html = render(
      { data: { ...snapshot(), env: 'testnet', marketSource }, error: null, at: Date.now() },
      translate,
    )
    assert.ok(html.includes(`${translate('tradingEnvironment')} · ${translate('envTestnet')}`))
    const viewport = /^<div class="bq-viewport"[^>]*>/u.exec(html)?.[0]
    assert.ok(viewport, 'the main slot needs its own scroll region outside the centered content')
    assert.ok(viewport.includes('role="region"') && viewport.includes('tabindex="0"'))
    assert.ok(viewport.includes(`aria-label="${translate('title')}"`))
    const row = /<p class="bq-market-source"[^>]*>[\s\S]*?<\/p>/u.exec(html)?.[0]
    assert.ok(row, 'normal built Client includes a visible source row')
    assert.ok(row.includes(translate(label)), 'normal built Client displays chart source independently of Profile')
    assert.doesNotMatch(row, /https?:|custom\.invalid|synthetic_private_context/u)
  }
}
for (const locale of ['en', 'zh'] as const) {
  const dictionary = dictionaries[locale]
  const conditionalHint =
    locale === 'zh'
      ? '后台循环默认关闭。模拟模式记录模拟决策。仅观察连接可通过「检查引擎」查看开仓控制和对账状态。原生策略请求仍需独立授权。'
      : 'The background loop is off by default. Simulation mode records simulated decisions. An observation-only connection lets Check engine show entry control and reconciliation status. Native strategy requests still require separate authorization.'
  const translate = (key: string) => dictionary[key] ?? key
  const native = {
    ...snapshot(),
    env: 'testnet',
    automation: 'background_testnet_requests',
    backgroundLoop: 'running',
    backgroundLoopEnvironment: 'testnet',
    backgroundLoopMode: 'native_testnet_requests',
    executionAuthority: 'native_testnet_owner',
  }
  const panel = (data: Record<string, unknown>) => {
    const markup = render({ data, error: null, at: Date.now() }, translate)
    const result = [...markup.matchAll(/<section class="bq-card bq-readiness"[\s\S]*?<\/section>/gu)].find((match) =>
      match[0].includes(`aria-label="${translate('readinessTitle')}"`),
    )
    assert.ok(result, 'normal panel must include readiness')
    return result[0]
  }
  const active = panel(native)
  const nativeLabel =
    locale === 'zh' ? 'AI 周期运行中（Testnet 策略请求）' : 'AI cycle running (Testnet strategy requests)'
  assert.ok(active.includes(nativeLabel), `${locale}: native running mode must describe Testnet strategy requests`)
  assert.ok(!active.includes(translate('readinessLoopRunning')), `${locale}: native mode must not say simulated only`)
  const simulated = panel({
    ...native,
    automation: 'background_simulated_decisions',
    backgroundLoopMode: 'simulated_decisions_only',
    executionAuthority: 'unavailable',
    backgroundLoopEnvironment: 'internal_paper',
  })
  assert.ok(simulated.includes(translate('readinessLoopRunning')))
  assert.ok(!simulated.includes(nativeLabel))
  assert.ok(active.includes(translate('readinessNativeHint')), `${locale}: native grant hint is retained`)
  for (const key of ['backgroundLoopMode', 'executionAuthority', 'backgroundLoopEnvironment', 'env']) {
    const partial = { ...native, [key]: undefined }
    const unknown = panel(partial)
    const unknownLabel = locale === 'zh' ? 'AI 决策中（执行模式未知）' : 'AI decision cycle (execution mode unknown)'
    assert.ok(unknown.includes(unknownLabel), `${locale}: incomplete ${key} must stay unknown`)
    assert.ok(!unknown.includes(nativeLabel) && !unknown.includes(translate('readinessLoopRunning')))
    if (key === 'backgroundLoopMode')
      assert.ok(
        unknown.includes(conditionalHint),
        `${locale}: missing mode needs conditional help instead of unconditional simulation`,
      )
  }
  assert.ok(
    panel({ ...native, backgroundLoopMode: 'simulated_decisions_only' }).includes(
      translate('readinessLoopRunningUnknown'),
    ),
  )
  const observationOnly = panel({
    ...native,
    automation: 'background_simulated_decisions',
    backgroundLoopMode: 'simulated_decisions_only',
    executionAuthority: 'unavailable',
  })
  assert.ok(simulated.includes(conditionalHint) && observationOnly.includes(conditionalHint))
  const contradictory = panel({ ...native, backgroundLoopMode: 'simulated_decisions_only' })
  assert.ok(contradictory.includes(conditionalHint))
  const liveReadiness = panel({ ...native, env: 'live' })
  assert.ok(liveReadiness.includes(translate('mainnetApprovalBound')))
  assert.ok(!liveReadiness.includes(conditionalHint) && !liveReadiness.includes(translate('readinessNativeHint')))
  assert.ok(panel(snapshot()!).includes(translate('readinessLoopDisabled')))
}

const populated = render({ data: snapshot(), error: null, at: Date.now() })
const live = render({ data: { ...snapshot(), env: 'live' }, error: null, at: Date.now() })
assert.ok(live.includes('mainnetTitle') && live.includes('mainnetStatusInitial') && live.includes('mainnetCheck'))
assert.ok(
  !live.includes('mainnetEntryAllowed') && !live.includes('mainnetProtected'),
  'mount shows a status only after observation',
)
assert.ok(!populated.includes('mainnetTitle'), 'Mainnet status belongs to the live Profile')
const testnetBook = render({ data: { ...snapshot(), env: 'testnet' }, error: null, at: Date.now() })
assert.ok(live.includes('exchangeBookTitle') && testnetBook.includes('exchangeBookTitle'))
assert.ok(
  live.includes('instrumentsTitle') &&
    testnetBook.includes('instrumentsTitle') &&
    populated.includes('instrumentsTitle'),
)
assert.ok(
  render({ data: null, error: 'snapshot-unavailable', at: 0 }).includes('instrumentsTitle'),
  'instruments mount independently of the candle snapshot',
)
assert.ok(
  render({ data: null, error: 'snapshot-unavailable', at: 0 }).includes('researchTitle'),
  'research mounts independently of the candle snapshot',
)
assert.ok(
  render({ data: null, error: 'snapshot-unavailable', at: 0 }).includes('strategyCenter'),
  'the strategy center mounts independently of the candle snapshot',
)
assert.ok(
  render({ data: null, error: 'snapshot-unavailable', at: 0 }).includes('riskTitle'),
  'risk mounts independently of the candle snapshot',
)
assert.ok(
  render({ data: null, error: 'snapshot-unavailable', at: 0 }).includes('settingsTitle'),
  'settings mount independently of the candle snapshot',
)
assert.ok(live.includes('exchangeBookInitial') && !live.includes('exchangeTotalEquity'))
assert.ok(populated.includes('exchangeBookTitle'), 'Demo keeps its read-only account entry visible')
const unconfiguredDemo = render({
  data: { ...snapshot(), demoObservationConfigured: false },
  error: null,
  at: Date.now(),
})
assert.ok(unconfiguredDemo.includes('exchangeBookTitle') && unconfiguredDemo.includes('exchangeBookDisabled'))
assert.ok(!unconfiguredDemo.includes('exchangeTotalEquity'), 'unconfigured Demo does not invent balances or fills')
assert.ok(populated.includes('bq-root'), 'panel root is missing')
const viewportStyles = /\.bq-viewport\s*\{([^}]+)\}/u.exec(populated)?.[1] ?? ''
assert.match(viewportStyles, /min-height:\s*0;/u, 'the flex item must fit the DSH main slot')
assert.match(viewportStyles, /overflow-y:\s*auto;/u, 'long panels must scroll without relying on the host')
assert.ok(populated.includes('64,321'), 'last price is not rendered')
assert.ok(populated.includes('bq-up') || populated.includes('bq-down'), 'change tone class is missing')
assert.ok(populated.includes('<svg'), 'chart is not rendered')
assert.ok(populated.includes('<polyline'), 'moving averages are not rendered')
assert.ok(populated.includes('bq-table'), 'paper book table is missing')
assert.ok(populated.includes('ETHUSDT'), 'paper position is missing')
assert.ok(populated.includes('ma_cross'), 'backtest strategy is missing')
assert.ok(populated.includes('19.81'), 'max drawdown is missing')
assert.ok(!populated.includes('NaN'), 'markup contains NaN')
assert.ok(!populated.includes('undefined'), 'markup contains undefined')
assert.ok(!populated.includes('Infinity'), 'markup contains Infinity')
assert.ok(populated.includes('AI simulated decisions'), 'AI card title is missing or not labeled as simulated')
assert.ok(populated.includes('higher timeframe trend up'), 'AI thesis is missing')
assert.ok(populated.includes('66.7'), 'AI hit rate is missing')
assert.ok(populated.includes('0.21'), 'AI Brier score is missing')
assert.ok(populated.includes('Quant engine / 量化引擎'), 'engine status card is missing')
assert.ok(populated.includes('Operating boundary'), 'operating boundary card is missing')
assert.ok(populated.includes('Exchange writes unavailable'), 'exchange execution boundary is not visible')
assert.ok(populated.includes('AI simulated decisions'), 'AI track is not labeled as simulated')
assert.ok(populated.includes('Conversation-triggered only'), 'conversation-only automation state is missing')
assert.ok(populated.includes('The background loop is disabled by default.'), 'background loop boundary is missing')
assert.ok(
  !populated.includes('approval-card'),
  'unavailable exchange writes must not look like a missing toggle or setup step',
)
assert.ok(populated.includes('Linear Testnet'), 'engine environment/category label is missing')
assert.ok(populated.includes('Not checked / 尚未检查'), 'SSR must not invent a completed engine request')
assert.ok(
  populated.includes('account, reconciliation and execution readiness unknown'),
  'unknown execution boundary is missing',
)
assert.ok(!populated.includes('Unavailable / 无法连接'), 'SSR must not claim the unqueried engine is unavailable')
assert.ok(populated.includes('Native internal paper / 原生内部模拟'), 'native-paper card is missing')
assert.ok(
  populated.includes('<details class="bq-system-details"><summary>System and runtime status</summary>'),
  'runtime diagnostics should be grouped in a collapsed details section',
)
assert.ok(
  populated.indexOf('Market view (display only)') < populated.indexOf('Operating boundary'),
  'market analytics should precede runtime diagnostics',
)
assert.ok(populated.includes('Market view (display only)'), 'display-only market filters need a clear heading')
assert.ok(
  populated.includes('Chart candle interval'),
  'chart interval must be distinguished from the AI holding horizon',
)
assert.ok(
  populated.includes('The AI independently chooses whether to trade'),
  'AI decision ownership must be clear beside display controls',
)
assert.ok(
  populated.includes('value="XRPUSDT"') && populated.includes('value="ADAUSDT"'),
  'chart suggestions must reflect the fresh AI-discovered candidate set',
)
assert.ok(!populated.includes('value="DOGEUSDT"'), 'chart suggestions must not invent a fixed starter universe')
assert.ok(populated.includes('Synthetic · no exchange connection'), 'native synthetic identity is missing')
assert.ok(
  populated.includes('Separate from legacy paper/AI books and Linear Testnet.'),
  'native/legacy/Testnet distinction is missing',
)
assert.ok(
  populated.includes('source: quant-engine-paper · environment: internal_paper'),
  'native-paper source/environment must be explicit',
)
assert.ok(populated.includes('Status is observation-only'), 'native-paper status must be explicitly read-only')
assert.ok(!populated.includes('Start paper / 启动模拟'), 'dashboard must not expose Start')
assert.ok(!populated.includes('Stop paper / 停止模拟'), 'dashboard must not expose Stop')
assert.ok(!populated.includes('Session / 会话:'), 'SSR must not invent native session state')

const completedCycle = render({
  data: {
    ...snapshot(),
    automation: 'background_simulated_decisions',
    backgroundLoop: 'idle',
    backgroundLoopEnvironment: 'testnet',
    backgroundLoopIntervalMs: 60_000,
    backgroundLoopLastRun: {
      outcome: 'completed',
      decisionsRecorded: 1,
      latestDecisionId: 'd1',
      latestDecisionStatus: 'open',
      completedAt: Date.now(),
    },
  },
  error: null,
  at: Date.now(),
})
assert.ok(completedCycle.includes('Last cycle receipt'), 'background cycle receipt needs a clear label')
assert.ok(
  completedCycle.includes('Cycle completed · 1 · Simulated position opened'),
  'persisted simulated decision status is not visible',
)
assert.ok(
  completedCycle.includes('no receipt is not the same as abstention'),
  'cycle hint must distinguish abstention from a missing receipt',
)

const noDecisionReceipt = render({
  data: {
    ...snapshot(),
    backgroundLoopLastRun: {
      outcome: 'completed',
      decisionsRecorded: 0,
      latestDecisionId: null,
      latestDecisionStatus: null,
      completedAt: Date.now(),
    },
  },
  error: null,
  at: Date.now(),
})
assert.ok(
  noDecisionReceipt.includes('No decision write receipt (does not prove abstention)'),
  'empty cycle must not be presented as an explicit abstention',
)

const empty = render({
  data: { ...snapshot({ withPosition: false }), klines: [], lastBacktest: null, lastSignal: null, ai: null },
  error: null,
  at: 0,
})
assert.ok(empty.includes('noPositions'), 'empty paper book is not reported')
assert.ok(empty.includes('noBacktest'), 'missing backtest is not reported')
assert.ok(empty.includes('aiNoDecision'), 'missing AI track is not reported')
assert.ok(!empty.includes('NaN'), 'empty markup contains NaN')

const staleCandidates = render({
  data: {
    ...snapshot(),
    aiCandidatePool: {
      category: 'linear',
      status: 'stale',
      observedAt: Date.now(),
      eligibleCount: 2,
      candidates: ['XRPUSDT', 'ADAUSDT'],
    },
  },
  error: null,
  at: Date.now(),
})
assert.ok(
  !staleCandidates.includes('value="ADAUSDT"'),
  'stale AI candidates must not be shown as current chart suggestions',
)

const failed = render({ data: null, error: 'HTTP 401', at: 0 })
assert.ok(failed.includes('HTTP 401'), 'error detail is not shown')
assert.ok(failed.includes('errorRoute'), 'error hint is not shown')
assert.ok(failed.includes('Not checked / 尚未检查'), 'chart failure must not fabricate engine state')
assert.ok(!failed.includes('Unavailable / 无法连接'), 'chart failure is not engine unavailability evidence')

const loading = renderToStaticMarkup(
  React.createElement(Panel, {
    t: testTranslate,
  }),
)
assert.ok(loading.includes('bq-root'), 'loading state did not render')
assert.ok(!loading.includes('NaN'), 'loading markup contains NaN')
for (const html of [loading, failed]) {
  for (const unverified of [
    'envDemo',
    'keysOff',
    'Exchange writes unavailable',
    '0.00 USDT',
    'noPositions',
    'noBacktest',
    'aiNoDecision',
  ]) {
    assert.ok(!html.includes(unverified), `missing observations must not claim ${unverified}`)
  }
}
const marketError = render({
  data: { ...snapshot(), ok: false, error: 'market offline' },
  error: 'market offline',
  at: 0,
})
assert.ok(marketError.includes('errorMarket') && !marketError.includes('errorRoute'))

console.log(
  'ok real React19 panel render: populated, empty, failed, loading, display-only filters and observation-only paper status (SSR effects do not run)\n',
)
