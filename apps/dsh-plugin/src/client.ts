import { enginePanel } from './client-engine.js'
import { exchangeBookPanel } from './client-exchange-book.js'
import { mainnetPanel } from './client-mainnet.js'
import { instrumentsPanel } from './client-instruments.js'
import { researchPanel } from './client-research.js'
import { strategyCenter } from './client-strategy-center.js'
import { riskPanel, prepareRiskDraft } from './client-risk.js'
import { settingsPanel } from './client-settings.js'
import { marketViewControls } from './client-market-view.js'
import { marketSourceRow } from './client-market-source.js'
import { paperPanel } from './client-paper.js'
import { readinessPanel } from './client-readiness.js'
type ReactRuntime = typeof import('react')
import { chartComponents } from './client-charts.js'
import { aiSummaryComponents } from './client-ai-summary.js'
import { snapshotHook } from './client-snapshot.js'
import type { PanelContext, PanelProps, Translate } from './client-types.js'

declare global {
  interface Window {
    __ModuleLoader__: {
      load(entry: { id: string; factory: (require: (name: string) => ReactRuntime) => void }): void
    }
  }
}

/**
 * Bybit quant panel, browser half.
 *
 * Contributes a "Bybit" row to the sidebar and a global main panel that polls
 * the Host's authenticated bridge route (`/api/bybit-quant`): live ticker,
 * candles with two SMAs, the simulated paper book, and the last backtest. The
 * native synthetic paper card is observation-only.
 */
import { en, zh } from './client-assets.js'
import { CSS } from './client-styles.js'
import { fmtPct, fmtPrice, fmtQty, fmtUsd, tone } from './client-format.js'

window.__ModuleLoader__.load({
  id: '@bybit-quant/dsh-plugin',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    const EnginePanel = enginePanel(React)
    const ExchangeBookPanel = exchangeBookPanel(React)
    const MainnetPanel = mainnetPanel(React)
    const InstrumentsPanel = instrumentsPanel(React)
    const ResearchPanel = researchPanel(React)
    const StrategyCenter = strategyCenter(React)
    const RiskPanel = riskPanel(React)
    const SettingsPanel = settingsPanel(React)
    const PaperPanel = paperPanel(React)
    const ReadinessPanel = readinessPanel(React)
    const { useCallback, useState } = React
    const { CandleChart, Sparkline } = chartComponents(React)
    const { AiPanel, Stat } = aiSummaryComponents(React, Sparkline)
    const useSnapshot = snapshotHook(React)

    /** Dictionary namespace owned by this plugin. */
    const NS = 'bybitQuant'
    /** Sidebar entry id; also the key of the main panel it opens. */
    const PANEL_ID = 'bybit-quant'
    const MarketViewControls = marketViewControls(React)
    const MarketSource = marketSourceRow(React)

    /** The panel itself. */
    function Panel(props: PanelProps) {
      const t: Translate = props.t ?? ((key) => key)
      const [symbol, setSymbol] = useState('BTCUSDT')
      const [draft, setDraft] = useState('BTCUSDT')
      const [category, setCategory] = useState('linear')
      const [interval, setIntervalValue] = useState('60')
      const [nonce, setNonce] = useState(0)
      const snapshot = useSnapshot({
        symbol,
        category,
        interval,
        nonce,
        ...(props.initial === undefined ? {} : { initial: props.initial }),
      })
      const data = snapshot.data
      const ticker = data?.ticker
      const paper = data?.paper
      const backtest = data?.lastBacktest
      const signal = data?.lastSignal
      const klines = data?.klines ?? []
      const profile = snapshot.profile
      const env = profile?.env
      const missing = t(snapshot.loading ? 'loading' : 'snapshotUnavailable')
      const unobserved = h('div', { className: 'bq-empty' }, missing)
      const envLabels = { live: 'envLive', testnet: 'envTestnet', demo: 'envDemo' }

      const applySymbol = useCallback(() => {
        const next = draft.trim().toUpperCase()
        if (next !== '' && next !== symbol) setSymbol(next)
      }, [draft, symbol])

      const content = h(
        'div',
        { className: 'bq-root' },
        h('style', { dangerouslySetInnerHTML: { __html: CSS } }),

        h(
          'div',
          { className: 'bq-head' },
          h('h1', { className: 'bq-title' }, t('title')),
          h(
            'div',
            { className: 'bq-badges' },
            h(
              'span',
              { className: `bq-badge ${env === 'live' ? 'bq-badge-warn' : ''}` },
              `${t('tradingEnvironment')} · ${env ? t(envLabels[env]) : missing}`,
            ),
            (env === 'live' || profile?.executionAuthority !== undefined) &&
              h(
                'span',
                { className: 'bq-badge bq-badge-warn' },
                t(
                  env === 'live'
                    ? 'mainnetApprovalBound'
                    : profile?.executionAuthority === 'native_testnet_owner'
                      ? 'nativeExecutionConfigured'
                      : 'writesUnavailable',
                ),
              ),
            typeof profile?.hasKeys === 'boolean' &&
              h('span', { className: 'bq-badge' }, t(profile.hasKeys ? 'keysOn' : 'keysOff')),
            h(
              'button',
              { type: 'button', className: 'bq-button', onClick: () => setNonce((value) => value + 1) },
              t('refresh'),
            ),
          ),
        ),
        h(
          'p',
          { className: 'bq-sub' },
          `${t('subtitle')}${snapshot.at > 0 ? ` · ${t('updated')} ${new Date(snapshot.at).toLocaleTimeString()}` : ''}`,
        ),

        snapshot.error !== null &&
          h(
            'div',
            { className: 'bq-error', role: 'alert' },
            h('div', { className: 'bq-error-title' }, t('errorFetch')),
            h('div', null, snapshot.error),
            h('div', { className: 'bq-hint' }, t(data?.ok === false ? 'errorMarket' : 'errorRoute')),
          ),

        h(MarketViewControls, {
          draft,
          category,
          interval,
          candidates: data?.aiCandidatePool?.status === 'fresh' ? data.aiCandidatePool.candidates : [],
          t,
          onDraftChange: setDraft,
          onApplySymbol: applySymbol,
          onCategoryChange: setCategory,
          onIntervalChange: setIntervalValue,
        }),

        h(MarketSource, { data, loading: snapshot.loading, t }),
        ticker !== undefined
          ? h(
              'div',
              { className: 'bq-price-row' },
              h('div', { className: 'bq-price' }, fmtPrice(ticker.last)),
              h(
                'div',
                { className: 'bq-price-meta' },
                h(
                  'div',
                  { className: 'bq-meta-item' },
                  h('span', { className: 'bq-meta-label' }, t('change24h')),
                  h('span', { className: `bq-meta-value ${tone(ticker.change24hPct)}` }, fmtPct(ticker.change24hPct)),
                ),
                h(
                  'div',
                  { className: 'bq-meta-item' },
                  h('span', { className: 'bq-meta-label' }, t('high24h')),
                  h('span', { className: 'bq-meta-value' }, fmtPrice(ticker.high24h)),
                ),
                h(
                  'div',
                  { className: 'bq-meta-item' },
                  h('span', { className: 'bq-meta-label' }, t('low24h')),
                  h('span', { className: 'bq-meta-value' }, fmtPrice(ticker.low24h)),
                ),
                h(
                  'div',
                  { className: 'bq-meta-item' },
                  h('span', { className: 'bq-meta-label' }, t('volume24h')),
                  h('span', { className: 'bq-meta-value' }, `${fmtUsd(ticker.turnover24h / 1e6, 1)}M`),
                ),
                ticker.fundingRate === undefined
                  ? null
                  : h(
                      'div',
                      { className: 'bq-meta-item' },
                      h('span', { className: 'bq-meta-label' }, t('funding')),
                      h(
                        'span',
                        { className: `bq-meta-value ${tone(ticker.fundingRate)}` },
                        fmtPct(ticker.fundingRate, 4),
                      ),
                    ),
              ),
            )
          : unobserved,

        h(
          'div',
          { className: 'bq-card', style: { marginTop: '12px' } },
          h(
            'div',
            { className: 'bq-legend' },
            h('span', null, 'MA20'),
            h('span', null, 'MA50'),
            h('span', null, `${klines.length} ${t('captionBars')}`),
          ),
          h(CandleChart, { klines, interval, t, aria: t('chartAria') }),
        ),

        h(InstrumentsPanel, { t }),
        h(ResearchPanel, { t }),
        h(StrategyCenter, { t }),
        h(RiskPanel, { key: `risk:${env ?? 'unknown'}`, t, prepareEmergency: props.prepareEmergency }),
        h(SettingsPanel, { t }),
        env === 'live' || env === 'testnet' || env === 'demo'
          ? h(ExchangeBookPanel, {
              key: `exchange-book:${env}`,
              environment: env === 'live' ? 'mainnet' : env,
              configured: env === 'demo' ? profile?.demoObservationConfigured : undefined,
              t,
            })
          : null,

        h(
          'div',
          { className: 'bq-grid' },
          h(
            'div',
            { className: 'bq-card' },
            h('h2', { className: 'bq-card-title' }, t('paper')),
            paper === undefined
              ? unobserved
              : h(
                  'div',
                  null,
                  h(
                    'div',
                    { className: 'bq-kv' },
                    h(Stat, { label: t('balance'), value: `${fmtUsd(paper.balanceUsd)} USDT` }),
                    h(Stat, { label: t('equity'), value: `${fmtUsd(paper.equityUsd)} USDT` }),
                    h(Stat, {
                      label: t('totalReturn'),
                      value: fmtPct(paper.totalReturnPct),
                      valueClass: tone(paper.totalReturnPct),
                    }),
                  ),
                  paper.positions.length === 0
                    ? h('div', { className: 'bq-empty' }, t('noPositions'))
                    : h(
                        'table',
                        { className: 'bq-table' },
                        h(
                          'thead',
                          null,
                          h(
                            'tr',
                            null,
                            h('th', null, t('colSymbol')),
                            h('th', { className: 'bq-num' }, t('colQty')),
                            h('th', { className: 'bq-num' }, t('colAvg')),
                            h('th', { className: 'bq-num' }, t('colMark')),
                            h('th', { className: 'bq-num' }, t('colPnl')),
                          ),
                        ),
                        h(
                          'tbody',
                          null,
                          paper.positions.map((position, positionIndex) =>
                            h(
                              'tr',
                              { key: position.key ?? `${position.symbol}-${positionIndex}` },
                              h(
                                'td',
                                null,
                                position.symbol,
                                h('span', { className: 'bq-meta-label' }, ` ${position.category}`),
                              ),
                              h('td', { className: 'bq-num' }, fmtQty(position.qty)),
                              h('td', { className: 'bq-num' }, fmtPrice(position.avgPrice)),
                              h('td', { className: 'bq-num' }, fmtPrice(position.markPrice)),
                              h(
                                'td',
                                { className: `bq-num ${tone(position.unrealizedPnlUsd)}` },
                                `${fmtUsd(position.unrealizedPnlUsd)} (${fmtPct(position.unrealizedPnlPct ?? 0)})`,
                              ),
                            ),
                          ),
                        ),
                      ),
                  h('div', { className: 'bq-hint', style: { marginTop: '10px' } }, t('recentTrades')),
                  paper.recentTrades.length === 0
                    ? h('div', { className: 'bq-empty' }, t('noTrades'))
                    : h(
                        'table',
                        { className: 'bq-table' },
                        h(
                          'tbody',
                          null,
                          paper.recentTrades.map((trade, index) =>
                            h(
                              'tr',
                              { key: `${trade.time}-${index}` },
                              h(
                                'td',
                                { className: trade.side === 'buy' ? 'bq-up' : 'bq-down' },
                                trade.side === 'buy' ? t('sideBuy') : t('sideSell'),
                              ),
                              h('td', null, trade.symbol),
                              h('td', { className: 'bq-num' }, fmtQty(trade.qty)),
                              h('td', { className: 'bq-num' }, fmtPrice(trade.price)),
                              h('td', { className: 'bq-num' }, new Date(trade.time).toLocaleTimeString()),
                            ),
                          ),
                        ),
                      ),
                ),
          ),
          h(
            'div',
            { className: 'bq-card' },
            h('h2', { className: 'bq-card-title' }, t('backtest')),
            backtest === undefined
              ? unobserved
              : backtest === null
                ? h('div', { className: 'bq-empty' }, t('noBacktest'))
                : h(
                    'div',
                    null,
                    h(
                      'div',
                      { className: 'bq-legend', style: { marginTop: 0, marginBottom: '8px' } },
                      h('span', null, `${backtest.strategy} · ${backtest.symbol} · ${backtest.interval}`),
                      h('span', null, `${backtest.metrics.bars} ${t('captionBars')}`),
                    ),
                    h(
                      'div',
                      { className: 'bq-kv' },
                      h(Stat, {
                        label: t('mReturn'),
                        value: fmtPct(backtest.metrics.totalReturnPct),
                        valueClass: tone(backtest.metrics.totalReturnPct),
                      }),
                      h(Stat, {
                        label: t('mBuyHold'),
                        value: fmtPct(backtest.metrics.buyHoldReturnPct),
                        valueClass: tone(backtest.metrics.buyHoldReturnPct),
                      }),
                      h(Stat, {
                        label: t('mDrawdown'),
                        value: `-${fmtUsd(backtest.metrics.maxDrawdownPct, 2)}%`,
                        valueClass: '',
                      }),
                      h(Stat, {
                        label: t('mWinRate'),
                        value: `${fmtUsd(backtest.metrics.winRatePct, 1)}%`,
                        valueClass: '',
                      }),
                      h(Stat, { label: t('mTrades'), value: String(backtest.metrics.trades), valueClass: '' }),
                      h(Stat, { label: t('mSharpe'), value: String(backtest.metrics.sharpe), valueClass: '' }),
                      h(Stat, {
                        label: t('mFees'),
                        value: `${fmtUsd(backtest.metrics.feeDragPct, 2)}%`,
                        valueClass: '',
                      }),
                    ),
                    h(Sparkline, { curve: backtest.curve }),
                    signal === null || signal === undefined
                      ? null
                      : h(
                          'div',
                          { style: { marginTop: '6px' } },
                          h('span', { className: 'bq-meta-label' }, `${t('signal')}: `),
                          h(
                            'span',
                            { className: signal.target === 'long' ? 'bq-up' : 'bq-meta-value' },
                            signal.target === 'long' ? t('long') : t('flat'),
                          ),
                          h('span', { className: 'bq-meta-label' }, ` · ${signal.time}`),
                        ),
                  ),
          ),
        ),

        h(
          'div',
          { className: 'bq-card', style: { marginTop: '12px' } },
          h('h2', { className: 'bq-card-title' }, t('aiTitle'), h('span', null, t('aiSub'))),
          data?.ai === undefined ? unobserved : h(AiPanel, { ai: data.ai, t }),
        ),

        h(
          'details',
          { className: 'bq-system-details' },
          h('summary', null, t('systemDetails')),
          env === 'live' ? h(MainnetPanel, { t }) : null,
          h(EnginePanel),
          h(PaperPanel),
          data?.automation === undefined ? unobserved : h(ReadinessPanel, { data, t }),
        ),

        env &&
          h(
            'p',
            { className: 'bq-hint' },
            t(
              env === 'live'
                ? 'mainnetPanelHint'
                : profile?.executionAuthority === 'native_testnet_owner'
                  ? 'nativeHint'
                  : 'hint',
            ),
          ),
      )
      // DSH clips the center column. Keep the scroll region at the slot edge even on wide screens.
      return h('div', { className: 'bq-viewport', role: 'region', 'aria-label': t('title'), tabIndex: 0 }, content)
    }

    function PanelIcon({ size }: { size?: number }) {
      const edge = Number.isFinite(size) ? size : 20
      return h(
        'svg',
        { width: edge, height: edge, viewBox: '0 0 20 20', 'aria-hidden': true, style: { display: 'block' } },
        h(
          'g',
          { fill: 'currentColor' },
          h('rect', { x: 3, y: 9, width: 3, height: 6, rx: 0.8 }),
          h('rect', { x: 8.5, y: 6.5, width: 3, height: 8.5, rx: 0.8 }),
          h('rect', { x: 14, y: 4, width: 3, height: 11, rx: 0.8 }),
        ),
        h(
          'g',
          { stroke: 'currentColor', strokeWidth: 1.2, strokeLinecap: 'round', opacity: 0.55 },
          h('line', { x1: 4.5, y1: 3, x2: 4.5, y2: 9 }),
          h('line', { x1: 10, y1: 2, x2: 10, y2: 6.5 }),
          h('line', { x1: 15.5, y1: 2, x2: 15.5, y2: 4 }),
        ),
      )
    }

    return {
      inject: ['slots', 'locale'],
      apply(ctx: PanelContext) {
        ctx.effect(() => ctx.locale.register(NS, { zh, en }), 'bybit-quant: panel dictionaries')
        const t = ctx.locale.bind(NS)

        ctx.slots.inject('main', () =>
          ctx.slots.register(
            {
              name: 'main',
              key: PANEL_ID,
              locale: NS,
              inject: () => ({ prepareEmergency: prepareRiskDraft(ctx) }),
            },
            Panel,
          ),
        )

        ctx.slots.inject('sidebar.panellist', () =>
          ctx.slots.register(
            {
              name: 'sidebar.panellist',
              id: PANEL_ID,
              order: 40,
              label: () => t('panel'),
              locale: NS,
            },
            PanelIcon,
          ),
        )
      },
    }
  },
})
