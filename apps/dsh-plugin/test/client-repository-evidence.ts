import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { repositoryEvidencePanel } from '../src/client-repository-evidence.ts'
import { enRepository, zhRepository } from '../src/client-repository-strings.ts'
import { browserStatusHarness } from './client-fixtures.ts'
import { repositoryPanelView, viewCommit, viewMarker } from './repository-panel-view-fixture.ts'
import { REPOSITORY_PANEL_PATH, REPOSITORY_READ_HEADER } from '../src/repository-panel-contract.ts'

const { renderToStaticMarkup } = createRequire(import.meta.url)('react-dom/server') as {
  renderToStaticMarkup(node: unknown): string
}
export async function checkRepositoryEvidenceUi(): Promise<void> {
  const prior = globalThis.fetch
  try {
    for (const dictionary of [enRepository, zhRepository]) {
      const t = (key: string) => dictionary[key as keyof typeof dictionary] ?? key
      let activate: (active: boolean) => void = () => {}
      const view = browserStatusHarness((runtime) => {
        const Component = repositoryEvidencePanel(runtime)
        return () => {
          const [active, setActive] = runtime.useState(true)
          activate = setActive
          return Component({ t, active })
        }
      }, dictionary.repositoryCheck)
      const node = (id: string) => {
        const found = view.inspect().find((item) => item.props.id === id)
        assert.ok(found, id)
        return found
      }
      const event = (id: string, name: string, value?: unknown) => {
        const handler = node(id).props[name] as ((value: unknown) => void) | undefined
        assert.ok(handler)
        handler(value)
        view.render()
      }
      const edit = (id: string, value: string) => event(id, 'onChange', { target: { value } })
      const submit = () => event('bq-repository-evidence-form', 'onSubmit', { preventDefault() {} })
      try {
        assert.equal(view.requests.length, 0)
        edit('bq-repository-selector', 'https://github.com/TauricResearch/TradingAgents?utm_source=ui')
        edit('bq-repository-path', 'README.md')
        submit()
        const first = view.requests.at(-1)!
        assert.equal(first.input, REPOSITORY_PANEL_PATH)
        assert.equal(first.init.method, 'POST')
        assert.equal(first.init.credentials, 'same-origin')
        assert.equal(new Headers(first.init.headers).get(REPOSITORY_READ_HEADER), '1')
        assert.deepEqual(JSON.parse(String(first.init.body)), {
          repository: 'https://github.com/TauricResearch/TradingAgents?utm_source=ui',
          path: 'README.md',
        })
        first.respond(repositoryPanelView())
        await view.settle()
        assert.equal(
          view.summary().split(dictionary.repositorySelected).length - 1,
          1,
          'success status is visible once',
        )
        assert.equal(
          view.inspect().filter((item) => item.props.role === 'status').length,
          1,
          'one status announcement region',
        )
        assert.equal(view.inspect().filter((item) => item.props['aria-live'] !== undefined).length, 1)
        assert.equal(node('bq-repository-status').props['aria-live'], 'polite')
        for (const label of [
          dictionary.repositoryMatched,
          dictionary.repositoryTruncated,
          dictionary.repositoryImplementation,
          dictionary.repositoryLicenses,
          dictionary.repositoryVersions,
          viewCommit,
          viewMarker,
        ])
          assert.ok(view.summary().includes(label), label)
        const expected = repositoryPanelView()
        assert.ok(expected.ok && expected.receipt.ok)
        assert.ok(view.summary().includes(expected.receipt.reference.source.expectedSha256))
        const html = renderToStaticMarkup(view.inspect()[0])
        assert.ok(html.includes('&lt;script&gt;'))
        assert.ok(
          !html.includes('<script>') &&
            !view.inspect().some((item) => Object.hasOwn(item.props, 'dangerouslySetInnerHTML')),
        )
        assert.equal(view.inspect().filter((item) => item.props['data-repository-proof']).length, 4)
        edit('bq-repository-selector', 'TradingAgents')
        assert.ok(!view.inspect().some((item) => item.props.id === 'bq-repository-result'))
        submit()
        const pending = view.requests.at(-1)!
        edit('bq-repository-revision', 'unreviewed')
        submit()
        assert.equal(pending.init.signal?.aborted, true)
        pending.respond(repositoryPanelView())
        const miss = view.requests.at(-1)!
        miss.respond({
          ok: true,
          environment: 'testnet',
          receipt: {
            ok: false,
            code: 'reviewed_reference_unavailable',
            reason: 'revision_not_reviewed',
            requested: {
              repository: 'TauricResearch/TradingAgents',
              revision: 'unreviewed',
              path: 'README.md',
              location: null,
            },
            repositoryIndex: {
              repository: 'TauricResearch/TradingAgents',
              defaultBranch: 'main',
              defaultCommit: viewCommit,
              observedAt: '2026-12-03',
            },
            availableSelections: expected.receipt.reference.availableSelections,
          },
        })
        await view.settle()
        assert.equal(view.summary().split(dictionary.repositoryMiss).length - 1, 1, 'miss status is visible once')
        assert.equal(
          view.inspect().filter((item) => item.props.role === 'status').length,
          1,
          'miss does not add a live region',
        )
        assert.equal(view.inspect().filter((item) => item.props['aria-live'] !== undefined).length, 1)
        assert.equal(node('bq-repository-status').props.children, dictionary.repositoryMiss)
        const count = view.requests.length
        const choose = view
          .inspect()
          .find(
            (item) =>
              item.type === 'button' && String(item.props.children).includes(`${dictionary.repositoryUse} README.md`),
          )
        assert.ok(choose)
        ;(choose.props.onClick as () => void)()
        view.render()
        assert.equal(view.requests.length, count, 'choice fills selector without performing a read')
        assert.equal(node('bq-repository-revision').props.value, viewCommit)
        assert.equal(node('bq-repository-path').props.value, 'README.md')
        for (const mode of ['source_unavailable', 'source_mismatch', 'license_unavailable'] as const) {
          submit()
          view.requests.at(-1)!.respond(repositoryPanelView(mode))
          await view.settle()
          assert.ok(
            view
              .summary()
              .includes(mode === 'source_mismatch' ? dictionary.repositoryMismatch : dictionary.repositoryUnavailable),
          )
        }
        submit()
        view.requests.at(-1)!.respond({ ok: false, code: 'ai_disabled' }, 403)
        await view.settle()
        assert.ok(view.summary().includes(dictionary.repositoryError_ai_disabled))
        submit()
        const bad = repositoryPanelView()
        assert.ok(bad.ok && bad.receipt.ok)
        bad.receipt.reference.source.sourceUrl = 'https://unapproved.example/source'
        view.requests.at(-1)!.respond(bad)
        await view.settle()
        assert.ok(view.summary().includes(dictionary.repositoryError_unavailable))
        submit()
        const closing = view.requests.at(-1)!
        activate(false)
        view.render()
        assert.equal(closing.init.signal?.aborted, true)
        closing.respond(repositoryPanelView())
        await view.settle()
        activate(true)
        view.render()
        assert.equal(view.requests.at(-1), closing, 'reopening does not repeat an old read')
        submit()
        const unmounted = view.requests.at(-1)!
        view.unmount()
        unmounted.respond(repositoryPanelView())
        await view.settle()
        assert.equal(unmounted.init.signal?.aborted, true)
        assert.equal(view.writesAfterUnmount(), 0)
      } finally {
        view.unmount()
      }
    }
    console.log(
      'ok repository UI EN/ZH: explicit input, independent full hashes/proofs, inert excerpts, miss recovery, stale abort, disabled/malformed and disposal',
    )
  } finally {
    globalThis.fetch = prior
  }
}
