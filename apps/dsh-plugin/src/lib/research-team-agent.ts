import {
  RESEARCH_CHALLENGE_PROMPT_VERSION,
  researchChallengePrompt,
  researchChallengeRetryPrompt,
} from '../prompts/bybit-quant/research-challenge-v3.js'
import { SUBMIT_CHALLENGE_TOOL } from './research-thesis-challenge.js'
import { randomUUID } from 'node:crypto'
import { RESEARCH_TEAM_PROMPT_VERSION, researchTeamPrompt } from '../prompts/bybit-quant/research-team-v4.js'
import {
  SCHEDULED_RESEARCH_PROMPT_VERSION,
  scheduledResearchPrompt,
} from '../prompts/bybit-quant/research-team-scheduled-v6.js'
import type { AgentHandle, AgentServices, ModelSelection } from './ai-agent-services.js'
import { researchSubmissionTool, type TeamRole } from './research-team-contract.js'

export function abortable<T>(work: Promise<T>, signal: AbortSignal): Promise<T> {
  let cancel!: () => void
  const aborted = new Promise<never>((_, reject) => {
    cancel = () => reject(new Error('research_turn_interrupted'))
    if (signal.aborted) cancel()
    else signal.addEventListener('abort', cancel, { once: true })
  })
  return Promise.race([work, aborted]).finally(() => signal.removeEventListener('abort', cancel))
}

async function release(handle: AgentHandle, idle: boolean): Promise<void> {
  const deadline = AbortSignal.timeout(5_000)
  if (!idle) {
    try {
      handle.agent.cancel({ kind: 'disposed' })
    } catch {
      /* awaiting idle is still necessary */
    }
    await abortable(handle.agent.whenIdle(), deadline)
  }
  await abortable(handle.dispose(), deadline)
}

export async function runResearchTurn(input: {
  services: AgentServices
  selection: ModelSelection
  role: TeamRole | 'challenge'
  ticket: string
  facts: string
  available: readonly string[]
  directionalReady: boolean
  scheduled?: boolean
  accepted: Promise<void>
  signal: AbortSignal
  markUncertain: () => void
  observeTurn?: () => void
}): Promise<void> {
  const {
    services,
    selection,
    role,
    ticket,
    facts,
    available,
    directionalReady,
    scheduled,
    accepted,
    signal,
    markUncertain,
  } = input
  if (signal.aborted) throw new Error('research_turn_interrupted')
  const creation = services.agents.create({
    sessionId: randomUUID(),
    agentOptions: { ...selection, maxTokens: role === 'portfolio' ? 1_200 : role === 'challenge' ? 1_000 : 600 },
    signal,
    setup(context) {
      context.tools.restrict({
        allow: [
          role === 'challenge' ? SUBMIT_CHALLENGE_TOOL : researchSubmissionTool(role, directionalReady, scheduled),
        ],
      })
      context.systemPrompt.section({
        name: `bybit-quant:${role === 'challenge' ? RESEARCH_CHALLENGE_PROMPT_VERSION : scheduled === true ? SCHEDULED_RESEARCH_PROMPT_VERSION : RESEARCH_TEAM_PROMPT_VERSION}:${role}`,
        order: 630,
        text:
          role === 'challenge'
            ? researchChallengePrompt(ticket)
            : scheduled === true
              ? scheduledResearchPrompt(role, ticket, available)
              : researchTeamPrompt(role, ticket, available, directionalReady),
      })
    },
  })
  let handle: AgentHandle
  try {
    handle = await abortable(creation, signal)
  } catch (error: unknown) {
    if (signal.aborted) {
      markUncertain()
      void creation.then((late) => release(late, false)).catch(() => undefined)
    }
    throw error
  }
  let finished: 'idle' | 'receipt' | undefined
  try {
    if (signal.aborted) throw new Error('research_turn_interrupted')
    let receiptAccepted = false
    void accepted.then(() => {
      receiptAccepted = true
    })
    for (let attempt = 0; attempt < (role === 'challenge' ? 2 : 1); attempt += 1) {
      const content = attempt === 0 ? facts : researchChallengeRetryPrompt(ticket)
      input.observeTurn?.()
      handle.agent.followup({ content: [{ type: 'text', text: content }], source: { kind: 'my-plugin' } })
      finished = await abortable(
        Promise.race([handle.agent.whenIdle().then(() => 'idle' as const), accepted.then(() => 'receipt' as const)]),
        signal,
      )
      if (finished === 'receipt' || receiptAccepted || signal.aborted) break
    }
  } catch {
    /* cancellation and disposal run before returning a bounded failure */
  }
  try {
    await release(handle, finished === 'idle')
  } catch {
    markUncertain()
    throw new Error('research_cleanup_unconfirmed')
  }
  if (finished === undefined) throw new Error('research_turn_incomplete')
}
