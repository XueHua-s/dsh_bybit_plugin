import assert from 'node:assert/strict'
import { runResearchTurn } from '../dist/lib/research-team-agent.js'
import type { AgentServices } from '../src/lib/ai-agent-services.ts'

for (const acceptAt of [1, 2, 0]) {
  let accept!: () => void
  const accepted = new Promise<void>((resolve) => {
    accept = resolve
  })
  let followups = 0
  let observedTurns = 0
  let disposed = 0
  let idle = Promise.resolve()
  const services: AgentServices = {
    agentDefaultModel: { currentSelection: () => ({ provider: 'fixture', model: 'fixture' }) },
    agents: {
      async create() {
        return {
          agent: {
            followup(message) {
              followups += 1
              if (followups === 2) assert.match(message.content[0]?.text ?? '', /No accepted challenge receipt/u)
              idle = Promise.resolve().then(() => {
                if (followups === acceptAt) accept()
              })
            },
            cancel() {},
            whenIdle: () => idle,
          },
          async dispose() {
            disposed += 1
          },
        }
      },
    },
  }
  await runResearchTurn({
    services,
    selection: { provider: 'fixture', model: 'fixture' },
    role: 'challenge',
    ticket: 'fixture',
    facts: '{}',
    available: ['market'],
    directionalReady: true,
    accepted,
    signal: new AbortController().signal,
    markUncertain: () => assert.fail('cleanup must complete'),
    observeTurn: () => {
      observedTurns += 1
    },
  })
  assert.equal(followups, acceptAt === 1 ? 1 : 2)
  assert.equal(observedTurns, followups)
  assert.equal(disposed, 1)
}
console.log('ok independent challenge retries once only without a receipt and never repeats an accepted turn')
