import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

export const PRODUCT_SKILL_NAMES = [
  'bybit-quant-operations',
  'quantitative-market-analysis',
  'quantitative-strategy-research',
  'quantitative-backtesting',
  'portfolio-risk-management',
  'algorithm-repository-audit',
] as const

export const PRODUCT_SKILL_PROVIDER = 'bybit-quant-skills'

// DSH dsh-v0.2.2-rc.5 skill registry's precedence for packaged providers.
const BUNDLED_SKILL_RANK = 600
const FRONTMATTER = /^---\r?\nname: ([a-z0-9-]+)\r?\ndescription: ([^\r\n]+)\r?\n---(?:\r?\n|$)/u

type SkillSummary = {
  readonly name: string
  readonly description: string
  readonly provider: typeof PRODUCT_SKILL_PROVIDER
  readonly source: 'bundled'
  readonly invocation: { readonly modelInvocable: true; readonly userInvocable: true }
  readonly path: string
  readonly resourceBase: { readonly kind: 'directory'; readonly path: string }
}

type SkillDefinition = SkillSummary & { readonly content: string }
type SkillCandidate = SkillSummary & { readonly rank: number; readonly locator: string }
type SkillLookup = { readonly signal?: AbortSignal }

type ProductSkillProvider = {
  readonly name: string
  list(options: SkillLookup): Promise<readonly SkillCandidate[]>
  get(
    candidate: { readonly name: string; readonly locator: unknown },
    options: SkillLookup,
  ): Promise<SkillDefinition | undefined>
}

/** Runtime subset of the official DSH registry API used by this Bundle. */
export type ProductSkillService = { registerProvider(make: () => ProductSkillProvider): () => void }

function readSkill(root: URL, name: string): SkillDefinition {
  const path = new URL(`${name}/SKILL.md`, root)
  const raw = readFileSync(path, 'utf8')
  const header = FRONTMATTER.exec(raw)
  const description = header?.[2]?.trim() ?? ''
  const content = header === null ? '' : raw.slice(header[0].length).trim()
  if (header?.[1] !== name || description.length === 0 || content.length === 0 || Buffer.byteLength(raw) > 16_384) {
    throw new Error(`Invalid packaged Bybit Quant Skill ${name}`)
  }
  return {
    name,
    description,
    content,
    path: fileURLToPath(path),
    source: 'bundled',
    provider: PRODUCT_SKILL_PROVIDER,
    invocation: { modelInvocable: true, userInvocable: true },
    resourceBase: { kind: 'directory', path: fileURLToPath(new URL('./', path)) },
  }
}

/** Load the package's fixed assets once. Catalog reads expose summaries only. */
export function createProductSkillProvider(root: URL): ProductSkillProvider {
  const definitions = new Map<string, SkillDefinition>()
  const candidates = PRODUCT_SKILL_NAMES.map((name) => {
    const { content, ...summary } = readSkill(root, name)
    definitions.set(name, { ...summary, content })
    return { ...summary, rank: BUNDLED_SKILL_RANK, locator: name }
  })
  return {
    name: PRODUCT_SKILL_PROVIDER,
    async list({ signal }) {
      signal?.throwIfAborted()
      return candidates
    },
    async get({ name, locator }, { signal }) {
      signal?.throwIfAborted()
      return name === locator ? definitions.get(name) : undefined
    },
  }
}
