import { researchReportKinds, researchSchema, validLabRequest } from '@bybit-quant/quant-api-client'
import type { HostRuntime, ToolSpec } from './host-runtime.js'
import { enumString, object } from './lib/bybit-read-schema.js'
import { labToolOutput } from './lib/strategy-tool-schema.js'

const invalid = { ok: false, code: 'invalid_arguments' } as const
const digest = /^[a-f0-9]{64}$/

export function registerResearchLabTools({ ctx, tool, engine }: HostRuntime): void {
  const lab = engine.researchLab

  function register(name: string, description: string, parameters: Record<string, unknown>, run: ToolSpec['run']) {
    ctx.tools.register(
      tool({
        name,
        description,
        parameters,
        outputSchema: labToolOutput(),
        concurrent: true,
        async run(args, exec) {
          const result = await run(args, exec)
          if (result !== null && typeof result === 'object' && 'ok' in result && 'status' in result) {
            const { status: _status, ...output } = result
            return output
          }
          return result
        },
      }),
    )
  }

  register(
    'quant_research_factor',
    'Measure one Alpha158 factor by chronological partition on a configured archive. Returns correlations and a research report ID.',
    researchSchema('FactorRequest', true),
    async (args, { signal }) => {
      if (!validLabRequest('FactorRequest', args)) return invalid
      return lab.factor(args, signal === undefined ? {} : { signal })
    },
  )

  register(
    'quant_generate_strategy_candidate',
    'Record a versioned candidate using validated parameter changes and a factor report from the same archive. The manifest awaits independent validation.',
    researchSchema('CandidateRequest', true),
    async (args, { signal }) => {
      if (!validLabRequest('CandidateRequest', args)) return invalid
      return lab.candidate(args, signal === undefined ? {} : { signal })
    },
  )

  register(
    'quant_evaluate_strategy_candidate',
    'Compare a frozen candidate with installed defaults on a later configured archive using native fills and shared costs. Returns a research report ID.',
    researchSchema('CandidateValidationRequest', true),
    async (args, { signal }) => {
      if (!validLabRequest('CandidateValidationRequest', args)) return invalid
      return lab.validateCandidate(args, signal === undefined ? {} : { signal })
    },
  )

  register(
    'quant_evaluate_model',
    'Evaluate a frozen registered model against an independent later archive with forecast and Nautilus baselines. Returns a research report ID.',
    researchSchema('ModelEvaluationRequest', true),
    async (args, { signal }) => {
      if (!validLabRequest('ModelEvaluationRequest', args)) return invalid
      return lab.evaluate(args, signal === undefined ? {} : { signal })
    },
  )

  register(
    'quant_get_research_report',
    'Read a stored factor, candidate, or model evaluation report, or verified registered model evidence, by type and digest.',
    object({ kind: enumString(researchReportKinds), report_sha256: { type: 'string', pattern: digest.source } }),
    async (args, { signal }) => {
      if (Object.keys(args).length !== 2 || typeof args.report_sha256 !== 'string' || !digest.test(args.report_sha256))
        return invalid
      const kind = researchReportKinds.find((value) => value === args.kind)
      return kind === undefined ? invalid : lab.report(kind, args.report_sha256, signal === undefined ? {} : { signal })
    },
  )
}
