/** State-specific team results, including sealed history and the deliberately smaller crash result. */
import type { ToolExecution } from '../host-runtime.js'
import {
  type Shape,
  advertisedOutput,
  array,
  checkedOutput,
  choices,
  failure,
  id,
  integer,
  literal,
  nullable,
  object,
  sha256,
  text,
  timestamp,
  union,
} from './ai-research-schema.js'
import {
  researchSnapshotOutput,
  frozenResearchOutput,
  researchTriggerOutput,
  researchPurpose,
} from './research-evidence-output.js'
import {
  analystOutput,
  researchInstrumentOutput,
  researchModelOutput,
  researchProposalOutput,
  roleActivityOutput,
  thesisChallengeOutput,
  thesisReviewOutput,
} from './research-report-output.js'
import { followUpResultViewOutput, verifiedFollowUpsOutput } from './research-follow-up-output.js'
import { assertResearchJobOutput } from './research-output-check.js'

const ok = literal(true)
const unavailable = failure([
  'invalid_arguments',
  'research_role_unavailable',
  'invalid_research_arguments',
  'research_team_unavailable',
  'research_team_busy',
  'research_model_unavailable',
  'research_store_unavailable',
])
const start = union(
  object({ ok, jobId: id, state: choices(['running', 'existing']), model: researchModelOutput }),
  unavailable,
)
const submit = union(
  object({ ok, state: literal('accepted') }),
  failure([
    'invalid_arguments',
    'research_role_unavailable',
    'invalid_research_arguments',
    'research_ticket_inactive',
    'research_report_invalid',
  ]),
)
const sealedFields = {
  ok,
  jobId: id,
  request: researchInstrumentOutput,
  startedAt: timestamp,
  completedAt: timestamp,
  purpose: researchPurpose,
  model: researchModelOutput,
  prompt_version: text,
  trigger: researchTriggerOutput,
  verified_follow_ups: verifiedFollowUpsOutput,
  snapshot: nullable(researchSnapshotOutput),
  reports: array(analystOutput),
  role_activity: roleActivityOutput,
  frozen_research: frozenResearchOutput,
  challenge_prompt_version: text,
  thesis_challenge: thesisChallengeOutput,
  record_sha256: sha256,
  follow_up_result: followUpResultViewOutput,
  thesis_review: thesisReviewOutput,
}
const sealedRequired = [
  'ok',
  'jobId',
  'request',
  'startedAt',
  'completedAt',
  'purpose',
  'model',
  'prompt_version',
  'snapshot',
  'reports',
  'record_sha256',
  'state',
  'proposal',
]
const get = union(
  object({
    ok,
    jobId: id,
    state: literal('running'),
    model: researchModelOutput,
    analystReceipts: { ...integer, minimum: 0, maximum: 7 },
  }),
  object({
    ok,
    jobId: id,
    state: literal('failed'),
    reason: literal('research_record_not_persisted'),
    proposal: { type: 'null' },
  }),
  object(
    {
      ok,
      jobId: id,
      state: literal('unsealed'),
      request: researchInstrumentOutput,
      startedAt: timestamp,
      purpose: researchPurpose,
      model: researchModelOutput,
      trigger: researchTriggerOutput,
      record_sha256: sha256,
      frozen_research: frozenResearchOutput,
      thesis_review: thesisReviewOutput,
      role_activity: roleActivityOutput,
    },
    ['ok', 'jobId', 'state', 'request', 'startedAt', 'purpose', 'model', 'record_sha256'],
  ),
  object({ ...sealedFields, state: literal('completed'), proposal: researchProposalOutput }, sealedRequired),
  object({ ...sealedFields, state: literal('failed'), reason: text, proposal: { type: 'null' } }, [
    ...sealedRequired,
    'reason',
  ]),
  failure(['invalid_arguments', 'invalid_research_id', 'research_job_not_found', 'research_record_unavailable']),
)
const outputs = { start, get, submit }
type Kind = keyof typeof outputs
export const researchToolOutput = (kind: Kind): Shape => advertisedOutput(outputs[kind])

export function checkedResearchOutput(kind: Kind, value: unknown): unknown {
  try {
    if (kind === 'get') assertResearchJobOutput(value)
    return checkedOutput(outputs[kind], value, 'invalid_research_tool_output')
  } catch (error: unknown) {
    if (kind === 'get') return { ok: false, code: 'research_record_unavailable' }
    throw error
  }
}

export function researchToolRun(
  kind: Kind,
  run: (args: Record<string, unknown>, execution: ToolExecution) => Promise<unknown>,
) {
  return async (args: Record<string, unknown>, execution: ToolExecution): Promise<unknown> =>
    checkedResearchOutput(kind, await run(args, execution))
}
