import { createHash } from 'node:crypto'
import type { PluginContext, ToolExecution } from '../host-runtime.js'

/** Ask using the actual same-process DSH caller identity, never the tool arguments. */
export async function approve(
  ctx: PluginContext,
  toolName: string,
  reason: string,
  { agent, callId, signal }: ToolExecution,
) {
  if (!signal || typeof agent !== 'object' || agent === null || typeof callId !== 'string' || callId.length === 0) {
    return 'approval_unavailable'
  }
  if (signal.aborted) return 'approval_cancelled'
  try {
    const outcome = await ctx.get?.('approval')?.request({ agent, toolName, reason, callId, signal })
    if (signal.aborted || outcome === 'cancelled') return 'approval_cancelled'
    if (outcome === 'rejected') return 'approval_rejected'
    return outcome === 'allowed-once' ? undefined : 'approval_unavailable'
  } catch {
    return signal.aborted ? 'approval_cancelled' : 'approval_unavailable'
  }
}

export function approvalRequestId(
  action: 'enable' | 'stop' | 'emergency' | 'exit' | 'demo-freeze' | 'demo-stop',
  { agent, callId, signal }: ToolExecution,
): string | undefined {
  if (
    typeof agent !== 'object' ||
    agent === null ||
    typeof callId !== 'string' ||
    callId.length === 0 ||
    callId.length > 512 ||
    signal === undefined
  )
    return undefined
  return `dsh-${action}-${createHash('sha256').update(callId).digest('hex')}`
}

export function mutationFacts<T>(result: { ok: true; data: T } | { ok: false; code: string; cause?: string }) {
  if (result.ok) return { ok: true, data: result.data }
  if (result.code === 'outcome_uncertain') {
    return { ok: false, code: result.code, cause: result.cause, recovery: { action: 'query_status' } }
  }
  return { ok: false, code: result.code }
}
