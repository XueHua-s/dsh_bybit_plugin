import { axisPrice, fmtBarTime, sma } from './client-format.js'
import type { CurvePoint, Translate } from './client-types.js'

export function chartComponents(React: typeof import('react')) {
  const h = React.createElement
  const { useMemo } = React

  /**
   * Candlestick chart with two SMAs, drawn as plain SVG with theme tokens.
   * @param {{ klines: number[][], interval: string, t: Function, aria: string }} props
   */
  function CandleChart({
    klines,
    interval,
    t,
    aria,
  }: {
    klines: number[][]
    interval: string
    t: Translate
    aria: string
  }) {
    const svg = React.useRef<SVGSVGElement>(null)
    const [width, setWidth] = React.useState(1000)
    const hasCandles = Array.isArray(klines) && klines.length >= 2
    React.useEffect(() => {
      const chart = svg.current
      if (!chart) return
      const measure = () => {
        const pixels = Math.round(chart.getBoundingClientRect().width)
        if (pixels > 0) setWidth(pixels)
      }
      measure()
      const observer = new ResizeObserver(measure)
      observer.observe(chart)
      return () => observer.disconnect()
    }, [hasCandles])
    const model = useMemo(() => {
      if (!hasCandles) return null
      const height = Math.max(180, Math.round(width * 0.34))
      const pad = { left: 6, right: 62, top: 12, bottom: 22 }
      const plotWidth = width - pad.left - pad.right
      const plotHeight = height - pad.top - pad.bottom
      const closes = klines.map((bar) => bar[4] ?? 0)
      const lows = klines.map((bar) => bar[3] ?? 0)
      const highs = klines.map((bar) => bar[2] ?? 0)
      const min = Math.min(...lows)
      const max = Math.max(...highs)
      const span = max - min || 1
      const step = plotWidth / klines.length
      const bodyWidth = Math.max(step * 0.62, 1)
      const x = (index: number): number => pad.left + step * (index + 0.5)
      const y = (price: number): number => pad.top + ((max - price) / span) * plotHeight
      const fast = sma(closes, 20)
      const slow = sma(closes, 50)
      const line = (series: number[]): string =>
        series
          .map((value, index) => (Number.isNaN(value) ? null : `${x(index).toFixed(1)},${y(value).toFixed(1)}`))
          .filter((point): point is string => point !== null)
          .join(' ')
      const grid = [0, 0.25, 0.5, 0.75, 1].map((ratio) => ({
        y: pad.top + plotHeight * ratio,
        price: max - span * ratio,
      }))
      const last = klines.length - 1
      const tickIndices = width < 300 || last < 2 ? [0, last] : [0, Math.floor(klines.length / 2), last]
      const ticks = tickIndices.map((index) => ({
        x: x(index),
        label: fmtBarTime(klines[index]?.[0] ?? 0, interval !== 'D'),
      }))
      return {
        height,
        pad,
        step,
        bodyWidth,
        span,
        x,
        y,
        grid,
        ticks,
        candles: klines.map((bar, index) => {
          const open = bar[1] ?? 0
          const high = bar[2] ?? 0
          const low = bar[3] ?? 0
          const close = bar[4] ?? 0
          return {
            index,
            up: close >= open,
            x: x(index),
            bodyTop: y(Math.max(open, close)),
            bodyHeight: Math.max(Math.abs(y(open) - y(close)), 1),
            wickTop: y(high),
            wickBottom: y(low),
          }
        }),
        fastLine: line(fast),
        slowLine: line(slow),
      }
    }, [hasCandles, klines, interval, width])

    if (model === null) return h('div', { className: 'bq-empty' }, t('empty'))
    const { height, pad, bodyWidth, span, grid, ticks, candles, fastLine, slowLine } = model
    return h(
      'svg',
      {
        className: 'bq-chart',
        ref: svg,
        viewBox: `0 0 ${width} ${height}`,
        role: 'img',
        'aria-label': aria,
        preserveAspectRatio: 'none',
      },
      h(
        'g',
        null,
        grid.map((line, index) =>
          h(
            'g',
            { key: `grid-${index}` },
            h('line', {
              x1: pad.left,
              x2: width - pad.right,
              y1: line.y,
              y2: line.y,
              className: 'bq-grid-line',
            }),
            h(
              'text',
              { x: width - pad.right + 6, y: line.y + 3, className: 'bq-axis-text' },
              axisPrice(line.price, span),
            ),
          ),
        ),
      ),
      h(
        'g',
        null,
        candles.map((candle) =>
          h(
            'g',
            { key: `c-${candle.index}` },
            h('line', {
              x1: candle.x,
              x2: candle.x,
              y1: candle.wickTop,
              y2: candle.wickBottom,
              className: candle.up ? 'bq-up' : 'bq-down',
              stroke: 'currentColor',
              strokeWidth: 1,
            }),
            h('rect', {
              x: candle.x - bodyWidth / 2,
              y: candle.bodyTop,
              width: bodyWidth,
              height: candle.bodyHeight,
              className: candle.up ? 'bq-up' : 'bq-down',
              fill: 'currentColor',
            }),
          ),
        ),
      ),
      fastLine === ''
        ? null
        : h('polyline', {
            points: fastLine,
            fill: 'none',
            stroke: 'var(--dsw-alias-brand-primary)',
            strokeWidth: 1.4,
            strokeLinejoin: 'round',
          }),
      slowLine === ''
        ? null
        : h('polyline', {
            points: slowLine,
            fill: 'none',
            stroke: 'var(--dsw-alias-state-warn-primary)',
            strokeWidth: 1.4,
            strokeLinejoin: 'round',
          }),
      h(
        'g',
        null,
        ticks.map((tick, index) =>
          h(
            'text',
            {
              key: `tick-${index}`,
              x: tick.x,
              y: height - 6,
              textAnchor: index === 0 ? 'start' : index === ticks.length - 1 ? 'end' : 'middle',
              className: 'bq-axis-text',
            },
            tick.label,
          ),
        ),
      ),
    )
  }

  /** Tiny equity sparkline for the last backtest. */
  function Sparkline({ curve }: { curve: CurvePoint[] }) {
    const geometry = useMemo(() => {
      if (!Array.isArray(curve) || curve.length < 2) return null
      const values = curve.map((point) => point.e)
      const min = Math.min(...values)
      const max = Math.max(...values)
      const span = max - min || 1
      return values
        .map(
          (value, index) =>
            `${((index / (values.length - 1)) * 300).toFixed(1)},${(38 - ((value - min) / span) * 34).toFixed(1)}`,
        )
        .join(' ')
    }, [curve])
    if (geometry === null) return null
    return h(
      'svg',
      { className: 'bq-spark', viewBox: '0 0 300 40', preserveAspectRatio: 'none', 'aria-hidden': true },
      h('polyline', {
        points: geometry,
        fill: 'none',
        stroke: 'var(--dsw-alias-state-success-primary)',
        strokeWidth: 1.5,
        strokeLinejoin: 'round',
      }),
    )
  }

  return { CandleChart, Sparkline }
}
