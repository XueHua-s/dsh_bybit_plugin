import type { PanelPayload, SnapshotInitial } from './client-types.js'

const POLL_MS = 5000

export function snapshotHook(React: typeof import('react')) {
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
  }): SnapshotInitial & { loading: boolean } {
    const [state, setState] = useState({
      data: initial?.data ?? null,
      error: initial?.error ?? null,
      loading: initial === undefined,
      at: initial?.at ?? 0,
    })
    const key = `${symbol}|${category}|${interval}|${nonce}`
    useEffect(() => {
      let cancelled = false
      let timer: ReturnType<typeof setTimeout> | null = null
      const query = `symbol=${encodeURIComponent(symbol)}&category=${encodeURIComponent(category)}&interval=${encodeURIComponent(interval)}&bars=180`
      async function tick() {
        try {
          const response = await fetch(`/api/bybit-quant?${query}`, { headers: { accept: 'application/json' } })
          if (!response.ok) throw new Error(`HTTP ${response.status}`)
          const data = (await response.json()) as PanelPayload
          if (cancelled) return
          setState({ data, error: data.ok ? null : (data.error ?? 'unknown error'), loading: false, at: Date.now() })
        } catch (error) {
          if (cancelled) return
          setState((previous) => ({
            data: previous.data,
            error: error instanceof Error ? error.message : String(error),
            loading: false,
            at: previous.at,
          }))
        }
        if (!cancelled) timer = setTimeout(tick, POLL_MS)
      }
      setState((previous) => ({ ...previous, loading: true }))
      tick()
      return () => {
        cancelled = true
        if (timer !== null) clearTimeout(timer)
      }
    }, [key])
    return state
  }

  return useSnapshot
}
