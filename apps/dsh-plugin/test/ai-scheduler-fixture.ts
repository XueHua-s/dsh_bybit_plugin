import assert from 'node:assert/strict'
import type { AgentServices } from '../dist/lib/ai-scheduler.js'
import type { AgentMessage } from '../src/lib/ai-agent-services.js'
import { assertPluginUserMessage } from './agent-message-contract.ts'

type Timer = ReturnType<typeof setTimeout>
export type FakeAgent = {
  followups: number
  messages: readonly AgentMessage[]
  cancelled: number
  disposed: number
  resolveIdle: () => void
  agent: { followup: (message: AgentMessage) => void; cancel: () => void; whenIdle: () => Promise<void> }
  handle: { agent: FakeAgent['agent']; dispose: () => Promise<void> }
}

export function fakeAgent(cancelResolvesIdle = true): FakeAgent {
  let resolveIdle!: () => void
  const idle = new Promise<void>((resolve) => {
    resolveIdle = resolve
  })
  let followups = 0
  const messages: AgentMessage[] = []
  let cancelled = 0
  let disposed = 0
  const agent: FakeAgent['agent'] = {
    followup: (message) => {
      assertPluginUserMessage(message)
      messages.push(message)
      followups += 1
    },
    cancel: () => {
      cancelled += 1
      if (cancelResolvesIdle) resolveIdle()
    },
    whenIdle: () => idle,
  }
  return {
    messages,
    get followups() {
      return followups
    },
    get cancelled() {
      return cancelled
    },
    get disposed() {
      return disposed
    },
    resolveIdle,
    agent,
    handle: {
      agent,
      dispose: async () => {
        disposed += 1
      },
    },
  }
}

export function harness() {
  const queued: Array<{ timer: Timer; callback: () => void; delayMs: number }> = []
  const cleared = new Set<Timer>()
  let token = 0
  const setTimer = (callback: () => void, delayMs = 0): Timer => {
    const timer = { token: token++ } as unknown as Timer
    queued.push({ timer, callback, delayMs })
    return timer
  }
  const clearTimer = (timer: Timer): void => {
    cleared.add(timer)
    const index = queued.findIndex((item) => item.timer === timer)
    if (index >= 0) queued.splice(index, 1)
  }
  const runTimer = (): void => {
    const item = queued.shift()
    assert.ok(item, 'expected a scheduled timer')
    if (!cleared.has(item.timer)) item.callback()
  }
  return { queued, setTimer, clearTimer, runTimer }
}

export function services(create: AgentServices['agents']['create']): AgentServices {
  return { agents: { create }, agentDefaultModel: { currentSelection: () => ({ provider: 'test', model: 'model' }) } }
}
