import type { DemoEntryAction } from '@bybit-quant/quant-api-client'
import type { HostRuntime, ToolExecution } from '../host-runtime.js'
import { approve, approvalRequestId, mutationFacts } from './trading-approval.js'

/** A Demo observation is never a grant: require separate configuration, owner confirmation and this DSH approval. */
export async function requestDemoEntryControl(
  { ctx, demo, settings }: Pick<HostRuntime, 'ctx' | 'demo' | 'settings'>,
  control: { name: string; action: DemoEntryAction; reason: string },
  exec: ToolExecution,
) {
  if (settings.env !== 'demo') return { ok: false, code: 'environment_mismatch' }
  if (!demo.controlConfigured || demo.sessionId === undefined) return { ok: false, code: 'demo_control_disabled' }
  const requestId = approvalRequestId(`demo-${control.action}`, exec)
  if (requestId === undefined) return { ok: false, code: 'approval_unavailable' }
  if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
  const observation = await demo.status(exec.signal)
  if (!observation.ok) return { ok: false, code: observation.code }
  const scope = observation.data.entry_control
  if (scope?.control_enabled !== true) return { ok: false, code: 'unavailable' }
  const cancellation = scope.cancellation_enabled
    ? `Cancellation is limited to the configured managed scope; ${scope.outside_native_scope} orders are outside it.`
    : `Cancellation is not configured; ${scope.managed_pending} managed orders may remain pending.`
  const approval = await approve(
    ctx,
    control.name,
    `Demo session ${demo.sessionId}. ${control.reason} ${cancellation}`,
    exec,
  )
  if (approval !== undefined) return { ok: false, code: approval }
  if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
  return mutationFacts(await demo.changeEntry(control.action, requestId, exec.signal))
}
