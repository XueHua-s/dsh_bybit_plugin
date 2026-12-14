import type * as React from 'react'
import type { Translate } from './client-types.js'
import type { ArtifactProof } from './lib/repository-source-evidence.js'
import type {
  RepositoryReceipt,
  RepositoryPanelResponse,
  RepositoryPanelSelector,
} from './repository-panel-contract.js'
import {
  REPOSITORY_PANEL_PATH,
  REPOSITORY_READ_HEADER,
  REPOSITORY_PANEL_TIMEOUT_MS,
} from './repository-panel-contract.ts'
import { readRepositoryPanelResponse } from './client-repository-response.ts'

type Success = Extract<RepositoryReceipt, { ok: true }>
type View = { query: object; response: RepositoryPanelResponse }

export function repositoryEvidencePanel(react: Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>) {
  const h = react.createElement
  const fact = (label: string, value: React.ReactNode, t: Translate) =>
    h('div', { className: 'bq-repository-fact' }, h('span', { className: 'bq-meta-label' }, t(label)), value)
  const stateLabel = {
    matched: 'repositoryMatched',
    unavailable: 'repositoryUnavailable',
    digest_mismatch: 'repositoryMismatch',
  }
  function proofCard(proof: ArtifactProof, role: string, title: string, t: Translate) {
    return h(
      'details',
      {
        className: 'bq-repository-proof',
        'data-repository-proof': role,
        'data-proof-path': proof.path,
        'data-proof-state': proof.verification,
        'data-excerpt-truncated': proof.excerptTruncated,
        key: `${role}:${proof.path}`,
        open: role === 'source',
      },
      h('summary', null, title, ' · ', proof.path, ' · ', t(stateLabel[proof.verification])),
      h('a', { href: proof.sourceUrl, target: '_blank', rel: 'noopener noreferrer' }, proof.sourceUrl),
      fact('repositoryExpected', h('code', { 'data-sha': 'expected' }, proof.expectedSha256), t),
      fact('repositoryObserved', h('code', { 'data-sha': 'observed' }, proof.observedSha256 ?? '—'), t),
      fact('repositoryBytes', `${proof.observedBytes ?? '—'} / ${proof.reviewedBytes}`, t),
      fact('repositoryChecked', new Date(proof.checkedAt).toLocaleString(), t),
      proof.licenseScope === null ? null : fact('repositoryScope', proof.licenseScope, t),
      proof.historicalTextLabels.length === 0
        ? null
        : fact('repositoryHistorical', proof.historicalTextLabels.join(' · '), t),
      h('p', { className: 'bq-meta-label', 'data-proof-reason': proof.reason }, proof.reason),
      h(
        'p',
        null,
        t(
          proof.excerpt === null
            ? 'repositoryNotShown'
            : proof.excerptTruncated
              ? 'repositoryTruncated'
              : 'repositoryNotTruncated',
        ),
      ),
      proof.excerpt === null
        ? null
        : h(
            'div',
            null,
            h('strong', null, t('repositoryExcerpt')),
            h('pre', { className: 'bq-repository-excerpt', 'data-proof-excerpt': role }, proof.excerpt.text),
          ),
    )
  }
  return function RepositoryEvidencePanel({ t, active }: { t: Translate; active: boolean }) {
    const [repository, setRepository] = react.useState('')
    const [revision, setRevision] = react.useState('')
    const [path, setPath] = react.useState('')
    const [query, setQuery] = react.useState<{ selector: RepositoryPanelSelector } | null>(null)
    const [view, setView] = react.useState<View | null>(null)
    react.useEffect(() => {
      if (!active) {
        if (query !== null) setQuery(null)
        return
      }
      if (query === null) return
      const controller = new AbortController()
      void (async () => {
        let result: RepositoryPanelResponse
        try {
          const response = await fetch(REPOSITORY_PANEL_PATH, {
            method: 'POST',
            cache: 'no-store',
            credentials: 'same-origin',
            redirect: 'error',
            headers: { accept: 'application/json', 'content-type': 'application/json', [REPOSITORY_READ_HEADER]: '1' },
            body: JSON.stringify(query.selector),
            signal: AbortSignal.any([controller.signal, AbortSignal.timeout(REPOSITORY_PANEL_TIMEOUT_MS)]),
          })
          const decoded = readRepositoryPanelResponse(await response.json())
          if (decoded === null || decoded.ok !== response.ok) throw Error('invalid_repository_view')
          result = decoded
        } catch {
          result = { ok: false, code: 'unavailable' }
        }
        if (!controller.signal.aborted) setView({ query, response: result })
      })()
      return () => controller.abort()
    }, [active, query])
    function edit(setter: (value: string) => void, value: string) {
      setter(value)
      setQuery(null)
      setView(null)
    }
    function choose(owner: string, commit: string, file: string) {
      setRepository(owner)
      setRevision(commit)
      setPath(file)
      setQuery(null)
      setView(null)
    }
    const result = active && query !== null && view?.query === query ? view.response : null
    const pending = active && query !== null && result === null
    function choices(items: Success['reference']['availableSelections'], owner: string) {
      return h(
        'details',
        { className: 'bq-repository-choices' },
        h('summary', null, t('repositoryChoices')),
        items.map((item) =>
          h(
            'section',
            { key: item.commit },
            h('code', { 'data-reviewed-commit': item.commit }, item.commit),
            h('p', null, item.revisionNames.join(' · ')),
            h(
              'div',
              { className: 'bq-repository-files' },
              item.paths.map((file) =>
                h(
                  'button',
                  {
                    type: 'button',
                    className: 'bq-button',
                    key: file.path,
                    onClick: () => choose(owner, item.commit, file.path),
                  },
                  `${t('repositoryUse')} ${file.path}`,
                ),
              ),
            ),
          ),
        ),
      )
    }
    function receipt(value: RepositoryReceipt) {
      if (!value.ok) {
        const index = 'repositoryIndex' in value ? value.repositoryIndex : undefined
        const requested = 'requested' in value ? value.requested : undefined
        const available = 'availableSelections' in value ? value.availableSelections : undefined
        const reason = 'reason' in value ? value.reason : undefined
        return h(
          'div',
          { id: 'bq-repository-miss' },
          h('p', null, reason === undefined ? value.code : t(`repositoryReason_${reason}`)),
          h('code', null, value.code, reason === undefined ? '' : ` · ${reason}`),
          requested === undefined
            ? null
            : fact('repositoryRequested', Object.values(requested).filter(Boolean).join(' · '), t),
          index === undefined
            ? null
            : fact('repositoryDefault', `${index.defaultBranch} · ${index.defaultCommit} · ${index.observedAt}`, t),
          available === undefined || index === undefined ? null : choices(available, index.repository),
        )
      }
      const reference = value.reference
      return h(
        'div',
        { id: 'bq-repository-result' },
        h('p', { 'data-selected-repository': reference.repository }, reference.repository),
        h('code', { 'data-selected-commit': reference.commit }, reference.commit),
        h('p', { 'data-selected-path': reference.source.path }, reference.source.path),
        h('p', null, t('repositoryLimits')),
        proofCard(reference.source, 'source', t('repositorySource'), t),
        reference.implementationEntry === null
          ? h('p', null, t('repositoryNoImplementation'))
          : proofCard(reference.implementationEntry, 'implementation', t('repositoryImplementation'), t),
        h('h4', null, t('repositoryLicenses')),
        reference.licenses.map((proof) => proofCard(proof, 'license', t('repositoryLicenses'), t)),
        h('h4', null, t('repositoryVersions')),
        reference.versions.map((version, index) =>
          h(
            'div',
            { key: index, 'data-version-basis': version.basis },
            h('p', null, `${version.kind} · ${version.value ?? '—'} · ${version.basis}`),
            version.fileProof === null
              ? h('p', null, t('repositoryNoVersionFile'))
              : proofCard(version.fileProof, `version-${index}`, t('repositoryVersions'), t),
          ),
        ),
        choices(reference.availableSelections, reference.repository),
      )
    }
    const field = (id: string, label: string, value: string, maxLength: number, setter: (value: string) => void) =>
      h(
        'label',
        { className: 'bq-field', htmlFor: id },
        h('span', { className: 'bq-label' }, t(label)),
        h('input', {
          id,
          className: 'bq-input',
          type: 'text',
          value,
          maxLength,
          spellCheck: false,
          onChange: (event: React.ChangeEvent<HTMLInputElement>) => edit(setter, event.target.value),
        }),
      )
    return h(
      'section',
      { id: 'bybit-quant-repository-evidence', className: 'bq-repository-evidence' },
      h('h3', null, t('repositoryTitle')),
      h('p', { className: 'bq-meta-label' }, t('repositoryIntro')),
      h(
        'form',
        {
          id: 'bq-repository-evidence-form',
          onSubmit: (event: React.FormEvent<HTMLFormElement>) => {
            event.preventDefault()
            setView(null)
            setQuery({
              selector: {
                repository: repository.trim(),
                ...(revision.trim() === '' ? {} : { revision: revision.trim() }),
                ...(path.trim() === '' ? {} : { path: path.trim() }),
              },
            })
          },
        },
        field('bq-repository-selector', 'repositoryLabel', repository, 2048, setRepository),
        h(
          'div',
          { className: 'bq-repository-selectors' },
          field('bq-repository-revision', 'repositoryRevision', revision, 96, setRevision),
          field('bq-repository-path', 'repositoryPath', path, 240, setPath),
        ),
        h(
          'button',
          {
            id: 'bq-repository-check',
            className: 'bq-button',
            type: 'submit',
            disabled: pending || repository.trim() === '',
          },
          t('repositoryCheck'),
        ),
      ),
      h(
        'p',
        { id: 'bq-repository-status', role: 'status', 'aria-live': 'polite', 'aria-atomic': true },
        t(
          pending
            ? 'repositoryChecking'
            : result === null
              ? 'repositoryReady'
              : result.ok
                ? result.receipt.ok
                  ? 'repositorySelected'
                  : 'repositoryMiss'
                : `repositoryError_${result.code}`,
        ),
      ),
      result?.ok === true ? receipt(result.receipt) : null,
    )
  }
}
