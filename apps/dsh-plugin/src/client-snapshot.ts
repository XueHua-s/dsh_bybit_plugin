import type { PanelPayload, SnapshotInitial } from './client-types.js'

const POLL_MS = 5000
const pending = { data: null, error: null, loading: true, at: 0 }
type ProfileFacts = Pick<PanelPayload, 'env' | 'demoObservationConfigured' | 'hasKeys' | 'executionAuthority'>
type Snapshot = SnapshotInitial & { loading: boolean; profile: ProfileFacts | null }

export function snapshotHook(React: Pick<typeof import('react'), 'useEffect' | 'useState'>) {
  const { useEffect, useState } = React

  /**
   * Poll the Host snapshot for one market selection.
   * `initial` supplies a first snapshot for the server-rendered tests; the
   * browser never passes it, so the panel starts in its loading state.
   */
  function useSnapshot({
    symbol,
    category,
    interval,
    nonce,
    initial,
  }: {
    symbol: string
    category: string
    interval: string
    nonce: number
    initial?: SnapshotInitial
  }): Snapshot {
    const selection = new URLSearchParams({ symbol, category, interval, bars: '180' }).toString()
    const [state, setState] = useState<Snapshot & { selection: string }>({
      selection,
      profile: initial?.data ?? null,
      data: initial?.data ?? null,
      error: initial?.error ?? null,
      loading: initial === undefined,
      at: initial?.at ?? 0,
    })
    useEffect(() => {
      const controller = new AbortController()
      let timer: ReturnType<typeof setTimeout> | null = null
      async function tick() {
        try {
          const response = await fetch(`/api/bybit-quant?${selection}`, {
            headers: { accept: 'application/json' },
            signal: controller.signal,
          })
          if (!response.ok) throw new Error(`HTTP ${response.status}`)
          const data = (await response.json()) as PanelPayload
          if (controller.signal.aborted) return
          setState({
            selection,
            profile: data,
            data,
            error: data.ok ? null : (data.error ?? 'unknown error'),
            loading: false,
            at: data.ticker === undefined ? 0 : (data.updatedAt ?? Date.now()),
          })
        } catch (error) {
          if (controller.signal.aborted) return
          setState((previous) => ({
            ...pending,
            selection,
            profile: previous.profile,
            error: error instanceof Error ? error.message : String(error),
            loading: false,
          }))
        }
        if (!controller.signal.aborted) timer = setTimeout(tick, POLL_MS)
      }
      setState((previous) =>
        previous.selection === selection
          ? { ...previous, loading: true }
          : { ...pending, selection, profile: previous.profile },
      )
      tick()
      return () => {
        controller.abort()
        if (timer !== null) clearTimeout(timer)
      }
    }, [selection, nonce])
    return state.selection === selection ? state : { ...pending, profile: state.profile }
  }

  return useSnapshot
}
