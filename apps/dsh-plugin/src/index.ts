/** DSH Host entry: compose runtime services and atomized tool registrars. */
import { BybitError } from './lib/bybit.js'
import { STRATEGY_SUMMARY } from './lib/strategies.js'
import { createHostRuntime } from './host-runtime.js'
import { createProductSkillProvider } from './lib/product-skills.js'
import { registerTools as registerAccountTools } from './host-tools-account.js'
import { registerBybitReadTools } from './host-tools-bybit-read.js'
import { registerMarketAnalysisTools } from './host-tools-market-analysis.js'
import { registerStrategyTools } from './host-tools-strategies.js'
import { registerResearchLabTools } from './host-tools-research-lab.js'
import { registerTradingTools } from './host-tools-trading.js'
import { registerTools as registerTradeTools } from './host-tools-trade.js'
import { registerTools as registerBacktestTools } from './host-tools-backtest.js'
import { registerTools as registerWatchlistTools } from './host-tools-watchlist.js'
import { registerTools as registerAiTools } from './host-tools-ai.js'
import { registerResearchTeamTools } from './host-tools-research-team.js'
import { registerScheduledResearch } from './host-scheduled-research.js'
import { registerTools as registerEngineTools } from './host-tools-engine.js'
import { registerTools as registerPaperTools } from './host-tools-paper.js'
import { registerPaperPanel } from './host-paper-panel.js'
import { registerPanel } from './host-panel.js'
import { registerInstrumentPanel } from './host-instrument-panel.js'
import { registerResearchPanel } from './host-research-panel.js'
import { registerStrategyCenter } from './host-strategy-center.js'
import { registerRiskPanel } from './host-risk-panel.js'
import { registerSettingsPanel } from './host-settings-panel.js'
import { registerBybitOAuthPanel } from './host-bybit-oauth-panel.js'
import { registerAgentApi } from './host-agent-api.js'
import { registerVenueHistoryPanel } from './host-venue-history-panel.js'
import type { PluginContext } from './host-runtime.js'

export const name = 'bybit-quant'
export const inject = ['tools', 'systemPrompt', 'credentials']

export function apply(ctx: PluginContext, config: Record<string, unknown> = {}): void {
  const runtime = createHostRuntime(ctx, config)
  registerEngineTools(runtime)
  registerPaperTools(runtime)
  registerAccountTools(runtime)
  registerBybitReadTools(runtime)
  registerMarketAnalysisTools(runtime)
  registerStrategyTools(runtime)
  registerResearchLabTools(runtime)
  registerTradingTools(runtime)
  registerTradeTools(runtime)
  registerBacktestTools(runtime)
  registerWatchlistTools(runtime)
  registerAiTools(runtime)
  registerResearchTeamTools(runtime)
  registerScheduledResearch(runtime, config.aiScheduledReviewEnabled === true)
  registerPaperPanel(ctx, runtime)
  registerPanel(ctx, runtime)
  registerInstrumentPanel(runtime)
  registerResearchPanel(runtime)
  registerStrategyCenter(runtime)
  registerRiskPanel(runtime)
  registerSettingsPanel(runtime)
  registerBybitOAuthPanel(runtime)
  registerAgentApi(runtime)
  registerVenueHistoryPanel(runtime)
  ctx.inject(['skills'], (services) => {
    services.skills?.registerProvider(() => createProductSkillProvider(new URL('../skills/', import.meta.url)))
  })
}

export { BybitError, STRATEGY_SUMMARY }
