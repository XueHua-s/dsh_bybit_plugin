/** Keep source and archive installation guidance consistent without rewriting rollback history. */
type ReadMember = (path: string) => string

const details = { en: 'docs/DETAIL.md', zh: 'README.zh-CN.md' } as const
const boundaries = {
  en: [/\bTestnet\b/iu, /\bMainnet\b/iu, /(?:disabled|off)/iu, /bybit_trade[^.]*preview/iu, /native[^.]*authoriz/iu],
  zh: [/Testnet/u, /Mainnet/u, /默认关闭/u, /bybit_trade[^。]*预演/u, /原生[^。]*授权/u],
} as const

function currentGuidance(version: string): boolean {
  const [major = 0, minor = 0, patch = 0] = version.split('.').map((part) => Number.parseInt(part, 10))
  return major > 1 || (major === 1 && (minor > 7 || (minor === 7 && patch >= 3)))
}

function record(value: unknown): Record<string, unknown> | undefined {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined
}

/** readMember must reject missing/nonregular files; no path supplied by metadata can escape the Bundle. */
export function validateBundlePresentation(version: string, readMember: ReadMember): void {
  for (const locale of ['en', 'zh'] as const) {
    const path = `locale/${locale}.json`
    const dictionary: unknown = JSON.parse(readMember(path))
    const meta = record(record(dictionary)?.meta)
    const detail = meta?.detail
    const description = meta?.description
    if (typeof description !== 'string' || description.trim() === '')
      throw new Error(`${path} meta.description must be a nonempty string`)
    if (
      typeof detail !== 'string' ||
      !/^[\w./-]+\.md$/u.test(detail) ||
      detail.startsWith('/') ||
      detail.split('/').some((part) => part === '..' || part === '.' || part === '')
    )
      throw new Error(`${path} meta.detail must be a safe relative Markdown path`)
    const content = readMember(detail)
    if (content.trim() === '') throw new Error(`${path} detail target is empty`)
    if (!currentGuidance(version)) continue
    if (detail !== details[locale]) throw new Error(`${path} meta.detail must be ${details[locale]}`)
    for (const boundary of boundaries[locale]) {
      if (!boundary.test(description))
        throw new Error(`${path} meta.description omits a default, preview or native-authorization boundary`)
    }
    if (/order submission is currently unavailable|当前不支持向交易所提交订单/iu.test(description))
      throw new Error(`${path} meta.description contains a blanket no-execution claim`)
    if (/profile's `cordis\.patch\.yml`|Testnet\/demo paper book and journal/iu.test(content))
      throw new Error(`${detail} contains obsolete managed-Profile or shared-storage guidance`)
  }
}
