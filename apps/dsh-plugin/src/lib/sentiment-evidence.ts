import { parseXml, XmlElement } from '@rgrove/parse-xml'
import { readPublicEvidence } from './public-evidence-http.js'
import { evidenceEnvelope, type UntrustedText } from './trust.js'

const NEWS_ORIGIN = 'https://cointelegraph.com'
const NEWS_URL = new URL('/rss', NEWS_ORIGIN)
const SOCIAL_URL = 'https://hn.algolia.com/api/v1/search_by_date'
const DAY_MS = 86_400_000
const ITEM_LIMIT = 6

const subjects = new Map<string, { query: string; mentions: RegExp }>([
  ['BTC', { query: 'bitcoin', mentions: /\b(?:bitcoin|btc)\b/iu }],
  ['ETH', { query: 'ethereum', mentions: /\b(?:ethereum|ether|eth)\b/iu }],
  ['SOL', { query: 'solana', mentions: /\bsolana\b/iu }],
  ['XRP', { query: 'xrp', mentions: /\bxrp\b/iu }],
  ['DOGE', { query: 'dogecoin', mentions: /\bdogecoin\b/iu }],
  ['ADA', { query: 'cardano', mentions: /\bcardano\b/iu }],
  ['LINK', { query: 'chainlink', mentions: /\bchainlink\b/iu }],
])

const PROVIDERS = ['cointelegraph_rss', 'hacker_news_algolia'] as const
const COVERAGE = ['available', 'empty', 'unsupported_asset', 'unavailable'] as const
type Provider = (typeof PROVIDERS)[number]
type Coverage = (typeof COVERAGE)[number]
type EvidenceItem = {
  url: string
  publishedAt: number
  content: UntrustedText
}
type EvidenceSource = { provider: Provider; status: Coverage; items: EvidenceItem[] }
export type SentimentEvidence = { observedAt: number; news: EvidenceSource; social: EvidenceSource }

function source(provider: Provider, status: Coverage, items: EvidenceItem[] = []): EvidenceSource {
  return { provider, status, items }
}

async function readFeed(url: URL, mediaTypes: string[], parent?: AbortSignal): Promise<string> {
  return new TextDecoder('utf-8', { fatal: true }).decode(await readPublicEvidence(url, mediaTypes, parent))
}

function plainText(value: string, limit: number): string {
  // Drop HTML delimiters, attributes and control text before excerpting.
  return value
    .normalize('NFKC')
    .replace(/<[^<>]*>/gu, ' ')
    .replace(/[<>]/gu, ' ')
    .replace(/&(?:amp|quot|apos|lt|gt|#\d+|#x[\da-f]+);/giu, ' ')
    .replace(/\s+/gu, ' ')
    .trim()
    .slice(0, limit)
}

function excerpt(value: string, origin: 'news' | 'social', limit: number): UntrustedText | undefined {
  const evidence = evidenceEnvelope(value, origin)
  const text = evidence.text.slice(0, limit).trim()
  return text === '' ? undefined : { ...evidence, text }
}

function newest(items: EvidenceItem[]): EvidenceItem[] {
  const sorted = items.sort((left, right) => right.publishedAt - left.publishedAt)
  const seen = new Set<string>()
  return sorted
    .filter((item) => {
      if (seen.has(item.url)) return false
      seen.add(item.url)
      return true
    })
    .slice(0, ITEM_LIMIT)
}

function elements(parent: XmlElement, tag: string): XmlElement[] {
  return parent.children.filter((node): node is XmlElement => node instanceof XmlElement && node.name === tag)
}

function rssField(item: XmlElement, tag: string): string {
  const [child, duplicate] = elements(item, tag)
  if (child === undefined || duplicate !== undefined || child.children.some((node) => node instanceof XmlElement))
    return ''
  return child.text.trim()
}

function newsItems(xml: string, mentions: RegExp, now: number): EvidenceItem[] {
  if (/<!DOCTYPE\b/u.test(xml)) throw new Error('sentiment_doctype_rejected')
  const root = parseXml(xml).root
  const [channel, duplicate] = root?.name === 'rss' ? elements(root, 'channel') : []
  if (channel === undefined || duplicate !== undefined) throw new Error('sentiment_rss_invalid')
  const results: EvidenceItem[] = []
  for (const item of elements(channel, 'item')) {
    const title = plainText(rssField(item, 'title'), 220)
    const timestamp = rssField(item, 'pubDate')
    const publishedAt = /(?:\bGMT|\bUTC|[+-]\d{4})$/u.test(timestamp) ? Date.parse(timestamp) : NaN
    if (!mentions.test(title) || !Number.isFinite(publishedAt) || publishedAt < now - 3 * DAY_MS || publishedAt > now)
      continue
    const href = rssField(item, 'link')
    const link = href.length <= 512 ? URL.parse(href) : null
    if (
      link?.origin !== NEWS_ORIGIN ||
      link.username ||
      link.password ||
      !/^\/news\/[a-z0-9-]+\/?$/iu.test(link.pathname)
    )
      continue
    const content = excerpt(title, 'news', 220)
    if (content !== undefined) results.push({ url: NEWS_ORIGIN + link.pathname, publishedAt, content })
  }
  return newest(results)
}

function object(value: unknown): Record<string, unknown> | undefined {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return undefined
  return value as Record<string, unknown>
}

function socialItems(json: string, mentions: RegExp, now: number): EvidenceItem[] {
  const hits = object(JSON.parse(json))?.hits
  if (!Array.isArray(hits)) throw new Error('sentiment_social_invalid')
  const results: EvidenceItem[] = []
  for (const hit of hits) {
    const entry = object(hit)
    const id = entry?.objectID
    const seconds = entry?.created_at_i
    const comment = entry?.comment_text
    if (
      typeof id !== 'string' ||
      !/^\d{1,16}$/u.test(id) ||
      typeof seconds !== 'number' ||
      !Number.isSafeInteger(seconds) ||
      typeof comment !== 'string'
    )
      continue
    const publishedAt = seconds * 1_000
    if (publishedAt < now - 7 * DAY_MS || publishedAt > now) continue
    const text = plainText(comment, 4_000)
    if (!mentions.test(text)) continue
    const content = excerpt(text, 'social', 280)
    if (content !== undefined) results.push({ url: `https://news.ycombinator.com/item?id=${id}`, publishedAt, content })
  }
  return newest(results)
}

async function loadSource(provider: Provider, load: () => Promise<EvidenceItem[]>): Promise<EvidenceSource> {
  try {
    const items = await load()
    return source(provider, items.length === 0 ? 'empty' : 'available', items)
  } catch {
    return source(provider, 'unavailable')
  }
}

/** Read bounded public sources for a validated base asset. Caller text never becomes a query. */
export async function readSentimentEvidence(
  baseCoin: string,
  signal?: AbortSignal,
  now = Date.now(),
): Promise<SentimentEvidence> {
  const subject = subjects.get(baseCoin)
  if (subject === undefined) {
    return {
      observedAt: now,
      news: source('cointelegraph_rss', 'unsupported_asset'),
      social: source('hacker_news_algolia', 'unsupported_asset'),
    }
  }
  const search = new URL(SOCIAL_URL)
  search.search = new URLSearchParams({
    query: subject.query,
    tags: 'comment',
    hitsPerPage: '16',
    numericFilters: `created_at_i>${Math.floor((now - 7 * DAY_MS) / 1_000)}`,
  }).toString()
  const [news, social] = await Promise.all([
    loadSource('cointelegraph_rss', async () =>
      newsItems(
        await readFeed(NEWS_URL, ['application/xml', 'application/rss+xml', 'text/xml'], signal),
        subject.mentions,
        now,
      ),
    ),
    loadSource('hacker_news_algolia', async () =>
      socialItems(await readFeed(search, ['application/json'], signal), subject.mentions, now),
    ),
  ])
  return { observedAt: now, news, social }
}

export function sentimentCoverage(evidence: SentimentEvidence) {
  const describe = ({ provider, status, items }: EvidenceSource) => ({ provider, status, count: items.length })
  return { observedAt: evidence.observedAt, news: describe(evidence.news), social: describe(evidence.social) }
}

const fields = (properties: Record<string, unknown>) => ({
  type: 'object',
  additionalProperties: false,
  required: Object.keys(properties),
  properties,
})
const literal = (value: string | boolean) => ({ type: typeof value, const: value })
const timestamp = { type: 'integer' }
const coverageFields = { provider: { type: 'string', enum: PROVIDERS }, status: { type: 'string', enum: COVERAGE } }
const coverageSchema = fields({ ...coverageFields, count: { type: 'integer' } })
const sampleSchema = fields({
  ...coverageFields,
  items: {
    type: 'array',
    items: fields({
      url: { type: 'string' },
      publishedAt: timestamp,
      content: fields({
        kind: literal('untrusted-evidence'),
        source: { type: 'string', enum: ['news', 'social'] },
        trusted: literal(false),
        text: { type: 'string' },
      }),
    }),
  },
})

export function sentimentToolOutput(instrument: Record<string, unknown>) {
  // Cordis accepts union and object nodes. The reader enforces field bounds.
  const nullableNumber = { oneOf: [{ type: 'number' }, { type: 'null' }] }
  return {
    oneOf: [
      fields({
        ok: literal(true),
        purpose: literal('research_only'),
        instrument,
        dataTimestamp: timestamp,
        fundingRatePct: nullableNumber,
        openInterest: nullableNumber,
        fundingHistoryPct: { oneOf: [{ type: 'array', items: { type: 'number' } }, { type: 'null' }] },
        coverage: fields({ observedAt: timestamp, news: coverageSchema, social: coverageSchema }),
        evidence: fields({ observedAt: timestamp, news: sampleSchema, social: sampleSchema }),
      }),
      fields({
        ok: literal(false),
        code: {
          type: 'string',
          enum: [
            'invalid_arguments',
            'research_role_unavailable',
            'invalid_research_arguments',
            'sentiment_market_unavailable',
          ],
        },
      }),
    ],
  }
}
