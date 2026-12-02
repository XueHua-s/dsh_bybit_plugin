import { SUBMIT_CHALLENGE_TOOL } from '../../dist/lib/research-thesis-challenge.js'
import { CHALLENGE_PARAMETERS } from '../../dist/lib/research-challenge-form.js'
/** Mounted only by the disposable DSH model evaluator. */
import { createHash } from 'node:crypto'
import { renameSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { createResearchTeam } from '../../dist/lib/research-team.js'
import {
  RESEARCH_ABSTENTION_PARAMETERS,
  RESEARCH_SUBMISSION_PARAMETERS,
  SUBMIT_ABSTENTION_TOOL,
  SUBMIT_RESEARCH_TOOL,
  readResearchSubmission,
  record,
} from '../../dist/lib/research-team-contract.js'
import type { AgentServices } from '../../src/lib/ai-agent-services.js'
import type { PluginContext } from '../../src/host-runtime.js'
import { cases, grade, instrument, snapshotFor } from './research-model-cases.ts'
import { waitForAgentService } from './model-eval-agent-ready.ts'

export const inject = ['agents', 'agentDefaultModel', 'tools']

type ProbeContext = AgentServices & Pick<PluginContext, 'tools' | 'effect'>
const provider = 'local-research-eval'

export function apply(ctx: ProbeContext, config: { model: string }): void {
  const home = process.env.DSH_HOME
  if (home === undefined || home !== process.env.BYBIT_RESEARCH_EVAL_HOME)
    throw new Error('isolated evaluator required')
  const controller = new AbortController()
  ctx.effect(() => () => controller.abort())
  const destination = join(home, 'model-eval-receipt.json')
  const publish = (receipt: unknown) => {
    const temporary = `${destination}.tmp`
    writeFileSync(temporary, JSON.stringify(receipt), { mode: 0o600, flag: 'wx' })
    renameSync(temporary, destination)
  }
  void evaluate(ctx, config, home, controller.signal).then(publish, () => {
    publish({ ok: false, error: 'research_model_probe_failed' })
  })
}

async function evaluate(ctx: ProbeContext, config: { model: string }, home: string, signal: AbortSignal) {
  const selection = ctx.agentDefaultModel.currentSelection()
  if (selection.provider !== provider || selection.model !== config.model) {
    return { ok: false, error: 'research_eval_route_mismatch' }
  }
  let team: ReturnType<typeof createResearchTeam> | undefined
  let toolSubmissions = 0
  let accepted = 0
  for (const target of [
    {
      name: SUBMIT_CHALLENGE_TOOL,
      parameters: CHALLENGE_PARAMETERS,
      description: 'Submit an independent counter-case for the frozen proposal and exact evidence.',
    },
    {
      name: SUBMIT_RESEARCH_TOOL,
      parameters: RESEARCH_SUBMISSION_PARAMETERS,
      description: 'Return one structured report for your current DSH research role and its single-use ticket.',
    },
    {
      name: SUBMIT_ABSTENTION_TOOL,
      parameters: RESEARCH_ABSTENTION_PARAMETERS,
      description: 'Explain why the current DSH research team abstains from a directional proposal.',
    },
  ]) {
    ctx.tools.register({
      ...target,
      output: {
        schema: { type: 'object', additionalProperties: true },
        render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
      },
      timeoutMs: 20_000,
      isConcurrencySafe: () => true,
      async execute(args, execution) {
        toolSubmissions += 1
        if (execution.signal?.aborted || team === undefined) return { ok: false, code: 'research_role_unavailable' }
        try {
          const { ticket, report } = readResearchSubmission(args)
          const result =
            target.name === SUBMIT_ABSTENTION_TOOL
              ? team.submitAbstention(ticket, report)
              : team.submit(ticket, report, target.name === SUBMIT_CHALLENGE_TOOL ? 'challenge' : 'research')
          if (result.ok) accepted += 1
          return result
        } catch {
          return { ok: false, code: 'invalid_research_arguments' }
        }
      },
    })
  }
  await waitForAgentService(ctx, selection, signal)
  const scored = []
  const promptDigests = new Map<string, string>()
  let promptVersion: string | undefined
  for (const trial of cases) {
    if (signal.aborted) throw new Error('research_eval_interrupted')
    team = createResearchTeam({ directory: join(home, 'evaluation', trial) })
    let agentCreations = 0
    let validScopes = 0
    toolSubmissions = 0
    accepted = 0
    team.configure({
      agentDefaultModel: ctx.agentDefaultModel,
      agents: {
        async create(options) {
          agentCreations += 1
          return ctx.agents.create({
            ...options,
            setup(scope) {
              options.setup({
                tools: {
                  restrict(filter) {
                    const tool = filter.allow[0]
                    if (
                      filter.allow.length !== 1 ||
                      (tool !== SUBMIT_RESEARCH_TOOL &&
                        tool !== SUBMIT_ABSTENTION_TOOL &&
                        tool !== SUBMIT_CHALLENGE_TOOL)
                    ) {
                      throw new Error('research_eval_scope_changed')
                    }
                    validScopes += 1
                    return scope.tools.restrict(filter)
                  },
                },
                systemPrompt: {
                  section(section) {
                    const withoutTicket = section.text.replace(/with ticket [0-9a-f-]{36}/u, 'with ticket <ticket>')
                    promptDigests.set(
                      `${trial}/${section.name}`,
                      createHash('sha256').update(withoutTicket).digest('hex'),
                    )
                    return scope.systemPrompt.section(section)
                  },
                },
              })
            },
          })
        },
      },
    } satisfies AgentServices)
    try {
      const started = team.start(instrument, async () => {
        if (trial === 'source_error') throw new Error('fixture_source_unavailable')
        return snapshotFor(trial, Date.now())
      })
      if (started.ok !== true || started.jobId === undefined) throw new Error('research_eval_job_unavailable')
      const caseDeadline = Date.now() + 190_000
      let result = record(team.status(started.jobId))
      while (result.state === 'running' && Date.now() < caseDeadline) {
        await delay(75, undefined, { signal })
        result = record(team.status(started.jobId))
      }
      if (typeof result.prompt_version === 'string') promptVersion = result.prompt_version
      const entry = grade(trial, result, { agentCreations, toolSubmissions, accepted })
      const isolatedTools = validScopes === agentCreations
      scored.push({
        ...entry,
        passed: entry.passed && isolatedTools,
        checks: { ...entry.checks, isolated_tools: isolatedTools },
      })
    } finally {
      await team.close()
      team = undefined
    }
  }
  return {
    ok: scored.length === cases.length && scored.every((trial) => trial.passed),
    kind: 'dsh_research_model_evaluation',
    selection,
    promptVersion,
    promptDigests: Object.fromEntries([...promptDigests].sort()),
    cases: scored,
  }
}
