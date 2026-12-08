import assert from 'node:assert/strict'
import { runResearchTurn } from '../dist/lib/research-team-agent.js'
import type { AgentServices } from '../src/lib/ai-agent-services.js'

let submit!: () => void
const accepted = new Promise<void>((resolve) => {
  submit = resolve
})
let stop!: () => void
const idle = new Promise<void>((resolve) => {
  stop = resolve
})
const lifecycle: string[] = []
const selection = { provider: 'fixture', model: 'receipt-probe' }
const services: AgentServices = {
  agentDefaultModel: { currentSelection: () => selection },
  agents: {
    async create() {
      return {
        agent: {
          followup() {
            submit()
          },
          whenIdle: () => idle,
          cancel() {
            lifecycle.push('cancel')
            stop()
          },
        },
        async dispose() {
          lifecycle.push('dispose')
        },
      }
    },
  },
}
const watchdog = setTimeout(
  () => assert.fail('accepted receipt should finish without waiting for extra model output'),
  1000,
)
try {
  await runResearchTurn({
    services,
    selection,
    role: 'market',
    ticket: 'fixture',
    facts: '{}',
    available: ['market'],
    directionalReady: false,
    signal: new AbortController().signal,
    accepted,
    markUncertain: () => assert.fail('the cancelled Agent confirmed idle and disposal'),
  })
  assert.deepEqual(lifecycle, ['cancel', 'dispose'])
} finally {
  clearTimeout(watchdog)
}
console.log('ok accepted research receipt ends the remaining model turn with confirmed cleanup')
