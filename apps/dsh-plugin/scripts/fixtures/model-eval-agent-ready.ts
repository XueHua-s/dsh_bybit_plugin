import { randomUUID } from 'node:crypto'
import { setTimeout as delay } from 'node:timers/promises'
import { abortable } from '../../dist/lib/research-team-agent.js'
import type { AgentServices, ModelSelection } from '../../src/lib/ai-agent-services.js'

/** The probe runs during SDK activation. Start scoring once scoped Agent creation is usable. */
export async function waitForAgentService(
  ctx: AgentServices,
  selection: ModelSelection,
  signal: AbortSignal,
): Promise<void> {
  const readiness = AbortSignal.any([signal, AbortSignal.timeout(10_000)])
  while (!readiness.aborted) {
    let configured = false
    const creating = Promise.resolve().then(() =>
      ctx.agents.create({
        sessionId: randomUUID(),
        agentOptions: { ...selection, maxTokens: 16 },
        signal: readiness,
        setup(scope) {
          scope.tools.restrict({ allow: [] })
          configured = true
        },
      }),
    )
    const handle = await abortable(creating, readiness).catch(() => {
      if (readiness.aborted) void creating.then((late) => late.dispose()).catch(() => undefined)
      return undefined
    })
    if (handle !== undefined) {
      await abortable(handle.dispose(), readiness)
      if (configured) return
    }
    await delay(100, undefined, { signal: readiness })
  }
  throw new Error('research_eval_agent_service_unavailable')
}
