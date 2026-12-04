import assert from 'node:assert/strict'
import { readSentimentEvidence, sentimentCoverage } from '../dist/lib/sentiment-evidence.js'

const originalFetch = globalThis.fetch
const now = Date.parse('2026-11-23T09:00:00Z')
const day = 86_400_000
let calls = 0

function item(title: string, slug: string, publishedAt: number) {
  return `<item><title>${title}</title><link>${slug}</link><pubDate>${new Date(publishedAt).toUTCString()}</pubDate></item>`
}

try {
  globalThis.fetch = async () => {
    calls += 1
    throw new Error('unexpected request')
  }
  const unsupported = await readSentimentEvidence('unknown source', undefined, now)
  assert.equal(unsupported.news.status, 'unsupported_asset')
  assert.equal(unsupported.social.status, 'unsupported_asset')
  assert.equal(calls, 0)

  const goodNews = 'https://cointelegraph.com/news/btc-analysis'
  globalThis.fetch = async (input) => {
    const url = new URL(String(input))
    if (url.hostname === 'cointelegraph.com') {
      const items = [
        item('Bitcoin old duplicate', goodNews, now - 2 * day),
        item('Bitcoin &amp; ETF demand', `${goodNews}?traffic=ignore#ignore`, now - day),
        item('Bitcoin future', 'https://cointelegraph.com/news/future', now + day),
        item('Bitcoin stale', 'https://cointelegraph.com/news/stale', now - 4 * day),
        item('Unrelated headline', 'https://cointelegraph.com/news/unrelated', now - day),
        item('Bitcoin invalid URL', 'http://127.0.0.1/unsafe', now - day),
      ]
      return new Response(`<rss><channel>${items.join('')}</channel></rss>`, {
        headers: { 'content-type': 'application/xml' },
      })
    }
    assert.equal(url.hostname, 'hn.algolia.com')
    const at = (elapsed: number) => (now - elapsed) / 1000
    return Response.json({
      hits: [
        { objectID: '100', created_at_i: at(day), comment_text: '<p>Bitcoin discussion</p>', author: 'discard-author' },
        { objectID: '101', created_at_i: at(8 * day), comment_text: 'Stale bitcoin post' },
        { objectID: '102', created_at_i: at(-day), comment_text: 'Future bitcoin post' },
        { objectID: '103', created_at_i: at(day), comment_text: 'Irrelevant post' },
        { objectID: '104?url=evil', created_at_i: at(day), comment_text: 'Not a valid reference to Bitcoin' },
      ],
    })
  }
  const evidence = await readSentimentEvidence('BTC', undefined, now)
  assert.deepEqual(sentimentCoverage(evidence), {
    observedAt: now,
    news: { provider: 'cointelegraph_rss', status: 'available', count: 1 },
    social: { provider: 'hacker_news_algolia', status: 'available', count: 1 },
  })
  assert.deepEqual(evidence.news.items[0], {
    url: goodNews,
    publishedAt: now - day,
    content: { kind: 'untrusted-evidence', source: 'news', trusted: false, text: 'Bitcoin & ETF demand' },
  })
  assert.deepEqual(evidence.social.items[0], {
    url: 'https://news.ycombinator.com/item?id=100',
    publishedAt: now - day,
    content: { kind: 'untrusted-evidence', source: 'social', trusted: false, text: 'Bitcoin discussion' },
  })

  globalThis.fetch = async (input) =>
    String(input).includes('cointelegraph.com')
      ? new Response('<!DOCTYPE rss SYSTEM "https://untrusted.invalid/file"><rss><channel/></rss>', {
          headers: { 'content-type': 'application/xml' },
        })
      : Response.json({ hits: [] })
  const malformed = await readSentimentEvidence('BTC', undefined, now)
  assert.equal(malformed.news.status, 'unavailable')
  assert.equal(malformed.social.status, 'empty')

  globalThis.fetch = async (input) => {
    if (String(input).includes('cointelegraph.com')) {
      return new Response('<rss><channel/></rss>', { headers: { 'content-type': 'application/xml' } })
    }
    const chunk = new Uint8Array(100_000)
    return new Response(
      new ReadableStream({
        start(controller) {
          controller.enqueue(chunk)
          controller.enqueue(chunk)
          controller.close()
        },
      }),
      { headers: { 'content-type': 'application/json' } },
    )
  }
  const oversized = await readSentimentEvidence('BTC', undefined, now)
  assert.equal(oversized.news.status, 'empty')
  assert.equal(oversized.social.status, 'unavailable')
  console.log('ok sentiment evidence fences request origins, document types, body size, identity and publication time')
} finally {
  globalThis.fetch = originalFetch
}
