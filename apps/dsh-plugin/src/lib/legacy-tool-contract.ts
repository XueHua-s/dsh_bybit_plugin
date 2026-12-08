/** Keep the seven compatibility tools' declared and executed contracts together. */
import type { ToolSpec } from '../host-runtime.js'
import { clean, pick } from './host-config.js'
import { validToolArguments } from './tool-arguments.js'
import { legacyMarketOutput } from './legacy-market-tool-schema.js'
import { legacyAnalysisOutput } from './legacy-analysis-tool-schema.js'

const outputs: Record<string, Record<string, unknown>> = {
  bybit_market: legacyMarketOutput.market,
  bybit_trade: legacyMarketOutput.trade,
  bybit_instruments: legacyMarketOutput.instruments,
  quant_backtest: legacyAnalysisOutput.backtest,
  quant_paper: legacyAnalysisOutput.paper,
  quant_watchlist: legacyAnalysisOutput.watchlist,
  quant_signals: legacyAnalysisOutput.signals,
}

/** DSH's schema subset has no tuple positions/lengths; enforce the unchanged rows here. */
function validRows(value: unknown): boolean {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return true
  const row = value as Record<string, unknown>
  if (row.kind === 'orderbook') {
    return [row.bids, row.asks].every(
      (levels) =>
        Array.isArray(levels) &&
        levels.every(
          (level: unknown) =>
            Array.isArray(level) &&
            level.length === 2 &&
            level.every((item: unknown) => typeof item === 'number' && Number.isFinite(item)),
        ),
    )
  }
  if (row.kind === 'kline') {
    return (
      Array.isArray(row.lastBars) &&
      row.lastBars.every(
        (bar: unknown) =>
          Array.isArray(bar) &&
          bar.length === 6 &&
          typeof bar[0] === 'string' &&
          bar.slice(1).every((item: unknown) => typeof item === 'number' && Number.isFinite(item)),
      )
    )
  }
  return true
}

export function legacyToolContract(spec: Omit<ToolSpec, 'outputSchema'>): ToolSpec {
  const outputSchema = outputs[spec.name]
  if (outputSchema === undefined) throw new Error('unsupported legacy tool contract')
  return {
    ...spec,
    outputSchema,
    async run(args, exec) {
      // Preserve the original discriminator errors without any I/O or coercion.
      if (!validToolArguments(spec.parameters, args)) {
        const properties = spec.parameters.properties as Record<string, { enum?: readonly string[] }>
        for (const key of (spec.parameters.required ?? []) as string[]) {
          const choices = properties[key]?.enum
          if (choices !== undefined) pick(args[key], choices, key)
        }
        throw new Error('invalid_arguments')
      }
      const value = clean(await spec.run(args, exec))
      if (!validToolArguments(outputSchema, value) || !validRows(value)) throw new Error('invalid_tool_output')
      return value
    },
  }
}
