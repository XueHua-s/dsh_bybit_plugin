import { createHash } from 'node:crypto'
import { readPublicEvidence } from './public-evidence-http.js'
import { evidenceEnvelope, type UntrustedText } from './trust.js'

export const RESEARCH_REFERENCE_IDS = ['tradingagents', 'tradingagents_skills', 'rd_agent', 'qlib'] as const
export type ResearchReferenceId = (typeof RESEARCH_REFERENCE_IDS)[number]
const VERIFICATIONS = ['matched', 'unavailable', 'digest_mismatch'] as const
type Verification = (typeof VERIFICATIONS)[number]

type Reference = {
  repository: string
  defaultBranch: string
  commit: string
  license: string
  sourcePath: string
  sourceSha256: string
  observation: string
  reviewedOn?: string
}

/** Reviewed anchors in docs/research/github-repository-audit.md. GitHub cannot modify this allowlist. */
const references: Record<ResearchReferenceId, Reference> = {
  tradingagents: {
    repository: 'TauricResearch/TradingAgents',
    defaultBranch: 'main',
    commit: '9fa1196fffbcfd9de5146d2dd2869df84ab99838',
    license: 'Apache-2.0',
    sourcePath: 'tradingagents/graph/setup.py',
    sourceSha256: 'a2790ebd549ff082e114b43201997ac29b7e58d00e643536d4ced8e949c855be',
    observation:
      'Independent analyst subgraphs join at a report barrier before bounded opposing research and risk stages. For Bybit, retain separate role evidence and evaluate whether disagreement adds information on fixed future samples. Keep execution and portfolio risk in the native engine.',
  },
  tradingagents_skills: {
    repository: 'TauricResearch/TradingAgents',
    defaultBranch: 'main',
    commit: '121265d18d467ac717f7af99cb0d669c15d2e73c',
    license: 'Apache-2.0',
    sourcePath: 'specs/skills/thesis-review/SKILL.md',
    sourceSha256: 'b2f90c83bcd85eb641fe7ffda88d77a4d6d93b6ecd7db5f7309c007150bec114',
    reviewedOn: '2026-12-03',
    observation:
      'TradingAgents 1.0.1 assigns an independent specialist the original thesis and its evidence identifiers. Test the Bybit proposal against the same frozen evidence, record an observable invalidation condition and check the result at the declared horizon.',
  },
  rd_agent: {
    repository: 'microsoft/RD-Agent',
    defaultBranch: 'main',
    commit: '484776c211e4fbbeef03e0ec00d6bbee7362a4f4',
    license: 'MIT',
    sourcePath: 'rdagent/app/qlib_rd_loop/quant.py',
    sourceSha256: 'f3e4d2f2bb74b12578860386ec96fc0d0c6f628105109a4d0db7091f254dbb2a',
    observation:
      'The Qlib loop separates factor and model hypotheses, coding, execution and feedback with an experiment trace. Borrow that separation for mutually exclusive Bybit ablations. Use the isolated runner and a fixed temporal evaluation budget for every candidate.',
  },
  qlib: {
    repository: 'microsoft/qlib',
    defaultBranch: 'main',
    commit: '54355232463878d2eebb91fe0ee5fa7fa1f5976c',
    license: 'MIT',
    sourcePath: 'qlib/contrib/data/loader.py',
    sourceSha256: '814b7f7ab3d418ae3c87ce352220080b239eba2670eac9e38376b794be4075cb',
    observation:
      'Alpha158 constructs price and volume expressions in configurable rolling windows. Our small independent factor subset uses closed Bybit candles. Evaluate causal alignment, funding, fees and market regime separately from the original stock labels and calendar.',
  },
}

export type RepositoryEvidence = Omit<Reference, 'observation'> & {
  id: ResearchReferenceId
  sourceUrl: string
  reviewedOn: string
  checkedAt: number
  verification: Verification
  observation: UntrustedText
}

/** Metadata-only legacy view. Direct reads reuse the selected artifact proof instead of fetching twice. */
export function researchReferenceMetadata(
  id: ResearchReferenceId,
): Omit<RepositoryEvidence, 'checkedAt' | 'verification'> {
  const { observation, reviewedOn = '2026-11-23', ...ref } = references[id]
  return {
    id,
    ...ref,
    reviewedOn,
    sourceUrl: `https://github.com/${ref.repository}/blob/${ref.commit}/${ref.sourcePath}`,
    observation: evidenceEnvelope(observation, 'github'),
  }
}

/** Verify an immutable reviewed file. Only the hash and local audit note leave this module. */
export async function readResearchReference(
  id: ResearchReferenceId,
  signal?: AbortSignal,
): Promise<RepositoryEvidence> {
  const { observation, reviewedOn = '2026-11-23', ...ref } = references[id]
  const path = `${ref.repository}/${ref.commit}/${ref.sourcePath}`
  let verification: Verification = 'unavailable'
  try {
    const bytes = await readPublicEvidence(new URL(path, 'https://raw.githubusercontent.com/'), ['text/plain'], signal)
    const observed = createHash('sha256').update(bytes).digest('hex')
    verification = observed === ref.sourceSha256 ? 'matched' : 'digest_mismatch'
  } catch {
    /* Keep review provenance when live confirmation fails. */
  }
  return {
    id,
    ...ref,
    sourceUrl: `https://github.com/${ref.repository}/blob/${ref.commit}/${ref.sourcePath}`,
    reviewedOn,
    checkedAt: Date.now(),
    verification,
    observation: evidenceEnvelope(observation, 'github'),
  }
}

export function isResearchReferenceId(value: unknown): value is ResearchReferenceId {
  return RESEARCH_REFERENCE_IDS.some((id) => id === value)
}

const fields = (properties: Record<string, unknown>) => ({
  type: 'object',
  additionalProperties: false,
  required: Object.keys(properties),
  properties,
})
const string = { type: 'string' }
const truth = (value: boolean) => ({ type: 'boolean', const: value })
const label = (value: string) => ({ type: 'string', const: value })

export const REPOSITORY_EVIDENCE_SCHEMA = fields({
  id: { type: 'string', enum: RESEARCH_REFERENCE_IDS },
  repository: string,
  defaultBranch: string,
  commit: string,
  license: string,
  sourcePath: string,
  sourceUrl: string,
  sourceSha256: string,
  reviewedOn: string,
  checkedAt: { type: 'integer' },
  verification: { type: 'string', enum: VERIFICATIONS },
  observation: fields({
    kind: label('untrusted-evidence'),
    source: label('github'),
    trusted: truth(false),
    text: string,
  }),
})

export const RESEARCH_REFERENCE_OUTPUT = {
  oneOf: [
    fields({
      ok: truth(true),
      purpose: label('research_only'),
      reference: REPOSITORY_EVIDENCE_SCHEMA,
    }),
    fields({
      ok: truth(false),
      code: { type: 'string', enum: ['research_role_unavailable', 'invalid_research_reference'] },
    }),
  ],
}
