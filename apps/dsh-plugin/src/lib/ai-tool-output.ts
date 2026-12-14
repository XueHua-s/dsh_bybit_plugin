import type { ToolExecution } from '../host-runtime.js'
import { advertisedOutput, checkedOutput, invalidArguments, type Shape, union } from './ai-research-schema.js'
import { aiBriefUnavailable, commonAiFailure, publicAiBriefOutput } from './ai-market-output.js'
import { aiDecisionOutput, aiReviewOutput, paperAiBriefOutput } from './ai-journal-output.js'
import { validToolArguments } from './tool-arguments.js'

const schemas = {
  brief: union(publicAiBriefOutput, paperAiBriefOutput, aiBriefUnavailable, invalidArguments),
  decision: union(aiDecisionOutput, commonAiFailure),
  review: union(aiReviewOutput, invalidArguments),
}
type Kind = keyof typeof schemas
export const aiToolOutput = (kind: Kind): Shape => advertisedOutput(schemas[kind])

export function checkedAiOutput(kind: Kind, value: unknown): unknown {
  const result = checkedOutput(schemas[kind], value, 'invalid_ai_tool_output') as Record<string, unknown>
  if (kind === 'decision' && 'accepted' in result) {
    if (result.accepted !== (result.status === 'open' || result.status === 'flat'))
      throw new Error('invalid_ai_tool_output')
    const receipt = result.decisionReceipt as Record<string, unknown> | undefined
    const decision = result.decision as Record<string, unknown> | undefined
    if (receipt && (receipt.status !== result.status || (decision && receipt.decisionId !== decision.id)))
      throw new Error('invalid_ai_tool_output')
    if (
      decision &&
      ((result.status === 'flat' && decision.action !== 'flat') ||
        (result.status === 'open' && decision.action === 'flat'))
    )
      throw new Error('invalid_ai_tool_output')
    const paper = result.paperReceipt as Record<string, unknown> | undefined
    if (paper && (paper.decision_id !== decision?.id || (result.accepted === true && paper.status !== 'filled')))
      throw new Error('invalid_ai_tool_output')
  }
  if (kind === 'review' && 'baseline' in result && (result.baseline === null) !== (result.comparison === null))
    throw new Error('invalid_ai_tool_output')
  return result
}

/** Inputs are checked without coercion before discovery, network requests or journal writes. */
export function aiToolRun(
  kind: Kind,
  parameters: Shape,
  run: (args: Record<string, unknown>, exec: ToolExecution) => Promise<unknown>,
) {
  return async (args: Record<string, unknown>, exec: ToolExecution): Promise<unknown> => {
    if (!validToolArguments(parameters, args)) return { ok: false, code: 'invalid_arguments' }
    return checkedAiOutput(kind, await run(args, exec))
  }
}
