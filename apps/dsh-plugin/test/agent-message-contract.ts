import assert from 'node:assert/strict'
import type { AgentMessage } from '../src/lib/ai-agent-services.js'

const observedIds = new Set<string>()

/** Public DSH UserMessage invariants, checked at the actual fixture receiver. */
export function assertPluginUserMessage(message: AgentMessage): void {
  assert.deepEqual(Object.keys(message).sort(), ['content', 'id', 'role', 'source'])
  assert.equal(message.role, 'user')
  assert.match(message.id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u)
  assert.equal(observedIds.has(message.id), false, 'every submission, including retries, needs a fresh message ID')
  observedIds.add(message.id)
  assert.deepEqual(message.source, { kind: 'my-plugin' })
  assert.equal(message.content.length, 1)
  assert.equal(message.content[0]?.type, 'text')
  assert.equal(typeof message.content[0]?.text, 'string')
  for (const value of [message, message.source, message.content, ...message.content])
    assert.equal(Object.isFrozen(value), true, 'the DSH message must be immutable at every level')
}
