import type * as React from 'react'
import type { Category } from './lib/bybit-types.js'
import type { Translate } from './client-types.js'
import {
  CATALOGUE_PATH,
  INSTRUMENT_PAGE_SIZE,
  WATCHLIST_LIMIT,
  WATCHLIST_PATH,
  WATCHLIST_SAVE_PATH,
  instrumentKey,
  type InstrumentPage,
  type InstrumentRow,
  type WatchedInstrument,
  type WatchlistResponse,
} from './instrument-panel-contract.ts'

type Runtime = Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>
type Failure = { ok: false; code: string }
type CatalogueView = { key: string; value: InstrumentPage | null }
type SaveState = { pending: boolean; controller: AbortController | null }
const tradingStatus: Record<InstrumentRow['status'], string> = {
  Trading: 'instrumentTrading',
  PreLaunch: 'instrumentPreLaunch',
  PendingOpen: 'instrumentPending',
  Delivering: 'instrumentDelivering',
  Settling: 'instrumentSettling',
  Closed: 'instrumentClosed',
}
const columns = [
  'instrumentSelect',
  'colSymbol',
  'instrumentStatus',
  'instrumentTick',
  'instrumentStep',
  'instrumentMinQuantity',
  'instrumentMinNotional',
]

async function request<T>(path: string, signal: AbortSignal, body?: string): Promise<T | Failure> {
  const response = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    headers:
      body === undefined
        ? { accept: 'application/json' }
        : { accept: 'application/json', 'content-type': 'application/json' },
    ...(body === undefined ? {} : { body }),
  })
  const data = (await response.json()) as T | Failure
  if (!response.ok && (data as Failure).ok !== false) throw new Error('instruments_request_failed')
  return data
}

const categoryLabel = (category: Category) => (category === 'spot' ? 'instrumentSpot' : 'instrumentPerpetual')

/** Catalogue navigation and display watchlist edits have no trading or strategy callbacks. */
export function instrumentsPanel(react: Runtime) {
  const h = react.createElement
  return function InstrumentsPanel({ t }: { t: Translate }) {
    const [active, activate] = react.useState(false)
    const [category, selectCategory] = react.useState<Category>('linear')
    const [input, changeInput] = react.useState('')
    const [search, searchFor] = react.useState('')
    const [page, showPage] = react.useState(0)
    const [catalogueCounter, refreshCatalogue] = react.useState(0)
    const [view, setView] = react.useState<CatalogueView | null>(null)
    const [preferenceCounter, refreshPreferences] = react.useState(0)
    const [preferences, setPreferences] = react.useState<WatchlistResponse | null>(null)
    const [preferenceFault, setPreferenceFault] = react.useState(false)
    const [draft, setDraft] = react.useState<WatchedInstrument[]>([])
    const [save, setSave] = react.useState<string | null>(null)
    const [writer] = react.useState<SaveState>(() => ({ pending: false, controller: null }))
    const queryKey = `${category}:${search}:${page}:${catalogueCounter}`

    react.useEffect(() => () => writer.controller?.abort(), [writer])
    react.useEffect(() => {
      if (!active) return
      const controller = new AbortController()
      const params = new URLSearchParams({ category, q: search, page: String(page) })
      void request<InstrumentPage>(`${CATALOGUE_PATH}?${params}`, controller.signal)
        .then((result) => {
          if (!controller.signal.aborted)
            setView({ key: queryKey, value: result.ok && result.category === category ? result : null })
        })
        .catch(() => {
          if (!controller.signal.aborted) setView({ key: queryKey, value: null })
        })
      return () => controller.abort()
    }, [active, category, search, page, queryKey])

    react.useEffect(() => {
      if (!active) return
      const controller = new AbortController()
      setPreferenceFault(false)
      void request<WatchlistResponse>(WATCHLIST_PATH, controller.signal)
        .then((result) => {
          if (!result.ok) throw new Error('watchlist_unavailable')
          if (controller.signal.aborted) return
          setPreferences(result)
          setDraft(result.entries)
          setSave(null)
        })
        .catch(() => {
          if (!controller.signal.aborted) setPreferenceFault(true)
        })
      return () => controller.abort()
    }, [active, preferenceCounter])

    const dirty = preferences !== null && JSON.stringify(draft) !== JSON.stringify(preferences.entries)
    const saving = save === 'instrumentSaving'
    const reloadNeeded = save === 'instrumentSaveConflict' || save === 'instrumentSaveUnknown'
    async function saveWatchlist() {
      if (!dirty || preferences === null || reloadNeeded || writer.pending) return
      writer.pending = true
      const controller = new AbortController()
      writer.controller = controller
      setSave('instrumentSaving')
      try {
        const result = await request<WatchlistResponse>(
          WATCHLIST_SAVE_PATH,
          controller.signal,
          JSON.stringify({ environment: preferences.environment, revision: preferences.revision, entries: draft }),
        )
        if (controller.signal.aborted) return
        if (!result.ok) {
          setSave(
            result.code === 'watchlist_conflict'
              ? 'instrumentSaveConflict'
              : result.code === 'instrument_unavailable'
                ? 'instrumentSaveUnavailable'
                : 'instrumentSaveUnknown',
          )
        } else if (result.environment === preferences.environment) {
          setPreferences(result)
          setDraft(result.entries)
          setSave('instrumentSaved')
        } else setSave('instrumentSaveUnknown')
      } catch {
        if (!controller.signal.aborted) setSave('instrumentSaveUnknown')
      } finally {
        writer.pending = false
        writer.controller = null
      }
    }

    const matched = view?.key === queryKey ? view : null
    const results = matched?.value
    const selected = new Set(draft.map(instrumentKey))
    const locked = preferences === null || saving || reloadNeeded
    function toggle(entry: WatchedInstrument) {
      if (locked) return
      const key = instrumentKey(entry)
      setSave(null)
      setDraft((previous) =>
        previous.some((item) => instrumentKey(item) === key)
          ? previous.filter((item) => instrumentKey(item) !== key)
          : previous.length < WATCHLIST_LIMIT
            ? [...previous, entry]
            : previous,
      )
    }

    return h(
      'details',
      {
        className: 'bq-card bq-instruments',
        onToggle: (event: React.SyntheticEvent<HTMLDetailsElement>) => {
          if (event.currentTarget.open) activate(true)
        },
      },
      h('summary', { className: 'bq-instrument-title' }, t('instrumentsTitle')),
      h(
        'form',
        {
          className: 'bq-instrument-filters',
          onSubmit: (event: React.FormEvent<HTMLFormElement>) => {
            event.preventDefault()
            searchFor(input.trim())
            showPage(0)
            refreshCatalogue((value) => value + 1)
          },
        },
        h(
          'label',
          { className: 'bq-field' },
          h('span', { className: 'bq-label' }, t('instrumentCategory')),
          h(
            'select',
            {
              className: 'bq-input',
              value: category,
              onChange: (event: React.ChangeEvent<HTMLSelectElement>) => {
                selectCategory(event.target.value === 'spot' ? 'spot' : 'linear')
                showPage(0)
              },
            },
            (['linear', 'spot'] as const).map((value) => h('option', { key: value, value }, t(categoryLabel(value)))),
          ),
        ),
        h(
          'label',
          { className: 'bq-field' },
          h('span', { className: 'bq-label' }, t('instrumentSearch')),
          h('input', {
            className: 'bq-input',
            type: 'search',
            value: input,
            maxLength: 32,
            pattern: '[A-Za-z0-9 \\/\\-]*',
            placeholder: t('instrumentSearchPlaceholder'),
            spellCheck: false,
            onChange: (event: React.ChangeEvent<HTMLInputElement>) => changeInput(event.target.value),
          }),
        ),
        h('button', { type: 'submit', className: 'bq-button' }, t('instrumentSearchSubmit')),
      ),
      h(
        'div',
        { role: 'status', className: 'bq-meta-label' },
        !active || matched === null
          ? t('loading')
          : results == null
            ? t('instrumentUnavailable')
            : `${results.total} ${t('instrumentRows')} · ${t(results.dataEnvironment === 'testnet' ? 'envTestnet' : 'envLive')} · ${t('updated')} ${new Date(results.observedAt).toLocaleTimeString()}`,
      ),
      results == null
        ? null
        : results.rows.length === 0
          ? h('p', { className: 'bq-empty' }, t('instrumentEmpty'))
          : h(
              'div',
              { className: 'bq-account-scroll' },
              h(
                'table',
                { className: 'bq-table', 'aria-label': t('instrumentsTitle') },
                h(
                  'thead',
                  null,
                  h(
                    'tr',
                    null,
                    columns.map((key) => h('th', { key, scope: 'col' }, t(key))),
                  ),
                ),
                h(
                  'tbody',
                  null,
                  results.rows.map((row) => {
                    const entry = { category, symbol: row.symbol }
                    const checked = selected.has(instrumentKey(entry))
                    return h(
                      'tr',
                      { key: row.symbol },
                      h(
                        'td',
                        null,
                        h('input', {
                          type: 'checkbox',
                          checked,
                          'aria-label': `${t('instrumentSelect')} ${row.symbol}`,
                          disabled:
                            locked || (!checked && (row.status !== 'Trading' || draft.length >= WATCHLIST_LIMIT)),
                          onChange: () => toggle(entry),
                        }),
                      ),
                      h('td', null, row.symbol),
                      h('td', null, t(tradingStatus[row.status])),
                      h('td', null, row.tickSize),
                      h('td', null, row.qtyStep),
                      h('td', null, row.minOrderQty ?? '—'),
                      h('td', null, row.minOrderAmount === null ? '—' : `${row.minOrderAmount} ${row.quoteCoin}`),
                    )
                  }),
                ),
              ),
            ),
      results == null || results.total <= INSTRUMENT_PAGE_SIZE
        ? null
        : h(
            'nav',
            { className: 'bq-instrument-pages', 'aria-label': t('instrumentsTitle') },
            h(
              'button',
              { type: 'button', className: 'bq-button', disabled: page === 0, onClick: () => showPage(page - 1) },
              t('instrumentPrevious'),
            ),
            `${page + 1} / ${Math.ceil(results.total / INSTRUMENT_PAGE_SIZE)}`,
            h(
              'button',
              {
                type: 'button',
                className: 'bq-button',
                disabled: (page + 1) * INSTRUMENT_PAGE_SIZE >= results.total,
                onClick: () => showPage(page + 1),
              },
              t('instrumentNext'),
            ),
          ),
      h(
        'div',
        { className: 'bq-instrument-watchlist' },
        h(
          'h3',
          { className: 'bq-card-title' },
          t('instrumentWatchlist'),
          preferences === null ? null : h('span', null, `${draft.length} / ${WATCHLIST_LIMIT}`),
        ),
        h('p', { className: 'bq-meta-label' }, t('instrumentWatchlistHint')),
        preferences === null
          ? null
          : draft.length === 0
            ? h('p', { className: 'bq-empty' }, t('instrumentWatchlistEmpty'))
            : h(
                'ul',
                { className: 'bq-instrument-tags' },
                draft.map((entry) =>
                  h(
                    'li',
                    { key: instrumentKey(entry) },
                    h('span', null, `${entry.symbol} · ${t(categoryLabel(entry.category))}`),
                    h(
                      'button',
                      {
                        type: 'button',
                        className: 'bq-button',
                        disabled: locked,
                        'aria-label': `${t('instrumentRemove')} ${entry.symbol} · ${t(categoryLabel(entry.category))}`,
                        onClick: () => toggle(entry),
                      },
                      '×',
                    ),
                  ),
                ),
              ),
        h(
          'div',
          { className: 'bq-instrument-pages' },
          h(
            'button',
            { type: 'button', className: 'bq-button', disabled: !dirty || locked, onClick: () => void saveWatchlist() },
            t('instrumentSave'),
          ),
          preferenceFault || reloadNeeded
            ? h(
                'button',
                {
                  type: 'button',
                  className: 'bq-button',
                  onClick: () => {
                    setPreferences(null)
                    refreshPreferences((value) => value + 1)
                  },
                },
                t('instrumentReload'),
              )
            : null,
          h(
            'span',
            { role: 'status', className: 'bq-meta-label' },
            save === null ? (preferenceFault ? t('instrumentWatchlistUnavailable') : '') : t(save),
          ),
        ),
      ),
    )
  }
}
