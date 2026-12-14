/** Real tar metadata regressions, with no Profile, network, credential or exchange access. */
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { bundleFiles, inspectBundleArchive } from '../scripts/bundle-archive.ts'

const root = fileURLToPath(new URL('..', import.meta.url))
const temporary = mkdtempSync(join(tmpdir(), 'bq-bundle-presentation-'))
const original = new Map(bundleFiles.map((file) => [file, readFileSync(join(root, file))]))
const manifest: unknown = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))
assert.ok(typeof manifest === 'object' && manifest !== null)
const packageFields: Record<string, unknown> = { ...manifest }
let serial = 0
function archive(version: string, edit: (files: Map<string, Buffer>) => void = () => {}): string {
  const stage = join(temporary, String(serial++))
  const files = new Map(original)
  files.set('package.json', Buffer.from(JSON.stringify({ ...packageFields, version })))
  edit(files)
  for (const [file, content] of files) {
    const target = join(stage, 'package', file)
    mkdirSync(dirname(target), { recursive: true })
    writeFileSync(target, content)
  }
  const target = `${stage}.tgz`
  const result = spawnSync('tar', ['-czf', target, '-C', stage, 'package'])
  assert.equal(result.status, 0)
  return target
}
function locale(files: Map<string, Buffer>, language: string, description: unknown, detail: string): void {
  files.set(`locale/${language}.json`, Buffer.from(JSON.stringify({ meta: { description, detail } })))
}
try {
  assert.equal(inspectBundleArchive(archive('1.7.3')), '1.7.3')
  assert.equal(
    inspectBundleArchive(
      archive('1.7.3', (files) => {
        locale(
          files,
          'en',
          'Testnet default, Mainnet off. bybit_trade gives previews. Native owners need separate authorization.',
          'docs/DETAIL.md',
        )
      }),
    ),
    '1.7.3',
    'ordinary wording edits must not require identical sentences',
  )
  for (const version of ['1.4.13', '1.7.2']) {
    const historical = archive(version, (files) => {
      locale(files, 'en', 'Exchange order submission is currently unavailable.', 'docs/DETAIL.md')
      locale(files, 'zh', '当前不支持向交易所提交订单。', 'docs/DETAIL.md')
    })
    assert.equal(inspectBundleArchive(historical), version, 'rollback copy keeps its historical semantics')
  }
  for (const language of ['en', 'zh']) {
    const detail = language === 'en' ? 'docs/DETAIL.md' : 'README.zh-CN.md'
    for (const description of ['', 12, 'Exchange order submission is currently unavailable.']) {
      assert.throws(() =>
        inspectBundleArchive(archive('1.7.3', (files) => locale(files, language, description, detail))),
      )
    }
    const good: unknown = JSON.parse(original.get(`locale/${language}.json`)!.toString())
    assert.ok(typeof good === 'object' && good !== null && 'meta' in good)
    const meta = good.meta as { description: string }
    for (const target of ['../outside.md', '/absolute.md', 'docs/missing.md'])
      assert.throws(() =>
        inspectBundleArchive(archive('1.7.3', (files) => locale(files, language, meta.description, target))),
      )
  }
  assert.throws(() => inspectBundleArchive(archive('1.7.3', (files) => files.delete('README.zh-CN.md'))))
  assert.throws(() =>
    inspectBundleArchive(
      archive('1.7.3', (files) => {
        const doc = files.get('docs/DETAIL.md')!.toString()
        files.set('docs/DETAIL.md', Buffer.from(doc + "\nEdit the profile's `cordis.patch.yml`.\n"))
      }),
    ),
  )
  console.log(
    'ok Bundle presentation: current bilingual boundary, flexible copy, legacy rollback, real tar path and detail failures',
  )
} finally {
  rmSync(temporary, { recursive: true, force: true })
}
