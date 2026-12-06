import { randomUUID } from 'node:crypto'
import { backgroundLoopPrompt } from '../prompts/bybit-quant/background-loop-v5.js'
import { backgroundPaperPrompt } from '../prompts/bybit-quant/background-paper-v1.js'
import { backgroundTestnetPrompt } from '../prompts/bybit-quant/background-testnet-v2.js'
import { backgroundMainnetPrompt } from '../prompts/bybit-quant/background-mainnet-v1.js'

/** Narrow, runtime-checked contract for the optional DSH Agent service. */
export type ModelSelection = { provider: string; model: string; reasoningEffort?: string }
export type AgentMessage = {
  readonly id: string
  readonly role: 'user'
  readonly content: readonly { readonly type: 'text'; readonly text: string }[]
  readonly source: { readonly kind: 'my-plugin' }
}

/** Plugin-authored user-role turn; its immutable ID identifies this submission, never a human authorization. */
export function createPluginUserMessage(text: string): AgentMessage {
  return Object.freeze({
    id: randomUUID(),
    role: 'user',
    content: Object.freeze([Object.freeze({ type: 'text', text })]),
    source: Object.freeze({ kind: 'my-plugin' }),
  })
}
export type ScopedAgentContext = {
  tools: { restrict(filter: { allow: readonly string[] }): unknown }
  systemPrompt: { section(section: { name: string; order: number; text: string }): unknown }
}
export type Agent = {
  followup(message: AgentMessage): void
  cancel(cause: { kind: 'disposed' }): void
  whenIdle(): Promise<void>
}
export type AgentHandle = { agent: Agent; dispose(): Promise<void> }
export type AgentServices = {
  agents: {
    create(options: {
      sessionId: string
      agentOptions: ModelSelection & { maxTokens: number }
      signal?: AbortSignal
      setup(context: ScopedAgentContext): void
    }): Promise<AgentHandle>
  }
  agentDefaultModel: { currentSelection(): ModelSelection }
}

/** Keep the model turn inside its explicit market-reading/simulated-decision capability. */
export const AI_LOOP_TOOL_ALLOWLIST = [
  'quant_brief',
  'quant_decide_background',
  'quant_review',
  'quant_signals',
  'bybit_market',
  'bybit_instruments',
  'quant_get_market_snapshot',
] as const

const testnetTools = [
  'quant_get_testnet_observation',
  'quant_get_testnet_strategy_plan',
  'quant_request_testnet_strategy',
  'quant_get_testnet_strategy_receipt',
] as const
export const MAINNET_LOOP_TOOL_ALLOWLIST = [
  'quant_brief',
  'quant_get_mainnet_observation',
  'quant_get_mainnet_strategy_plan',
  'quant_request_mainnet_strategy',
  'quant_get_mainnet_strategy_receipt',
] as const

export const PAPER_LOOP_TOOL_ALLOWLIST = ['quant_brief', 'quant_decide_background'] as const

export function configureBackgroundAgent(
  context: ScopedAgentContext,
  cycleId: string,
  options: { environment: string; nativeTestnet?: boolean; nativeMainnet?: boolean },
): void {
  if (options.environment === 'internal_paper') {
    context.tools.restrict({ allow: PAPER_LOOP_TOOL_ALLOWLIST })
    context.systemPrompt.section({
      name: 'bybit-quant:background-paper-v1',
      order: 621,
      text: backgroundPaperPrompt(cycleId),
    })
    return
  }
  if (options.nativeMainnet === true) {
    context.tools.restrict({ allow: MAINNET_LOOP_TOOL_ALLOWLIST })
    context.systemPrompt.section({
      name: 'bybit-quant:background-mainnet-v1',
      order: 621,
      text: backgroundMainnetPrompt(cycleId),
    })
    return
  }
  const nativeTestnet = options.nativeTestnet === true
  context.tools.restrict({ allow: nativeTestnet ? testnetTools : AI_LOOP_TOOL_ALLOWLIST })
  context.systemPrompt.section({
    name: nativeTestnet ? 'bybit-quant:background-testnet-v2' : 'bybit-quant:background-loop-v5',
    order: 621,
    text: nativeTestnet ? backgroundTestnetPrompt(cycleId) : backgroundLoopPrompt(cycleId),
  })
}

export function isAgentServices(value: unknown): value is AgentServices {
  if (!isRecord(value)) return false
  const agents = value.agents
  const defaultModel = value.agentDefaultModel
  return (
    isRecord(agents) &&
    typeof agents.create === 'function' &&
    isRecord(defaultModel) &&
    typeof defaultModel.currentSelection === 'function'
  )
}

export function safeSelection(services: AgentServices): ModelSelection | undefined {
  try {
    const selection = services.agentDefaultModel.currentSelection()
    if (
      typeof selection.provider !== 'string' ||
      selection.provider.trim() === '' ||
      typeof selection.model !== 'string' ||
      selection.model.trim() === ''
    )
      return undefined
    return {
      provider: selection.provider.trim(),
      model: selection.model.trim(),
      ...(typeof selection.reasoningEffort === 'string' ? { reasoningEffort: selection.reasoningEffort } : {}),
    }
  } catch {
    return undefined
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}
