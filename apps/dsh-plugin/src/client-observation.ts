import type * as React from 'react'

export type ObservationView<T> =
  | { phase: 'observed'; data: T }
  | {
      phase: 'initial' | 'checking' | 'disabled' | 'unavailable' | 'stale'
    }

type ObservationResult<T> =
  | { phase: 'observed'; data: T; expiresAt: number }
  | { phase: 'disabled' | 'unavailable' | 'stale' }

/** Own the lifetime of a manual read from the authenticated panel bridge. */
export function observationHook(react: Pick<typeof React, 'useState' | 'useEffect'>) {
  return function useObservation<T, Scope>(
    view: 'mainnet' | 'trading-book',
    scope: Scope,
    decode: (value: unknown, scope: Scope, now: number) => ObservationResult<T>,
    timeoutMs = 5_000,
  ) {
    const [request, requestRead] = react.useState(0)
    const [state, setState] = react.useState<ObservationView<T>>({ phase: 'initial' })
    react.useEffect(() => {
      if (request === 0) return
      const controller = new AbortController()
      let expiry: ReturnType<typeof setTimeout> | undefined
      const deadline = setTimeout(() => {
        controller.abort()
        setState({ phase: 'unavailable' })
      }, timeoutMs)
      async function observe() {
        try {
          const response = await fetch(`/api/bybit-quant?view=${view}`, {
            method: 'GET',
            signal: controller.signal,
            cache: 'no-store',
            credentials: 'same-origin',
            redirect: 'error',
            headers: { accept: 'application/json' },
          })
          if (!response.ok) throw new Error('observation_unavailable')
          const value: unknown = await response.json()
          if (controller.signal.aborted) return
          const now = Date.now()
          const output = decode(value, scope, now)
          if (output.phase !== 'observed') {
            setState(output)
          } else if (output.expiresAt <= now) {
            setState({ phase: 'stale' })
          } else {
            setState({ phase: 'observed', data: output.data })
            expiry = setTimeout(() => setState({ phase: 'stale' }), output.expiresAt - now)
          }
        } catch {
          if (!controller.signal.aborted) setState({ phase: 'unavailable' })
        } finally {
          clearTimeout(deadline)
        }
      }
      void observe()
      return () => {
        controller.abort()
        clearTimeout(deadline)
        if (expiry !== undefined) clearTimeout(expiry)
      }
    }, [request, view, scope, decode, timeoutMs])
    return {
      state,
      check() {
        setState({ phase: 'checking' })
        requestRead((previous) => previous + 1)
      },
    }
  }
}
