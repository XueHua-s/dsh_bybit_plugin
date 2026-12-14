import type { HostRuntime } from './host-runtime.js'
import { isCurrentScheduledReview, publicResearchSnapshot } from './host-tools-research-team.js'

const POLL_MS = 60_000

/** Start research on newly published evidence through the team's existing record boundary. */
export function registerScheduledResearch(runtime: HostRuntime, enabled: boolean): void {
  const { ctx, engine, researchTeam, settings } = runtime
  if (!enabled || !settings.aiEnabled || settings.env !== 'testnet') return

  ctx.effect(() => {
    const lifetime = new AbortController()
    const { signal } = lifetime
    let timer: ReturnType<typeof setTimeout> | undefined
    let pending: Promise<void> | undefined

    async function check(): Promise<void> {
      if (signal.aborted) return
      const result = await engine.researchLab.scheduledReviews({ signal })
      if (!result.ok || signal.aborted) return
      const now = Date.now()
      const current = result.data.items.filter((review) => isCurrentScheduledReview(review, now))
      const verifiedFollowUps = await researchTeam.reconcileFollowUps(current, now, signal)
      if (signal.aborted || researchTeam.runtimeStatus().state !== 'idle') return
      for (const review of current.sort((a, b) => a.window_end_ms - b.window_end_ms)) {
        if (!isCurrentScheduledReview(review, Date.now())) continue
        const request = { category: 'linear', symbol: review.symbol } as const
        const started = researchTeam.start(
          request,
          (jobSignal) => publicResearchSnapshot(runtime, request, jobSignal, review),
          {
            scheduleSha256: review.schedule_sha256,
            evidenceSha256: review.evidence_sha256,
            windowEndMs: review.window_end_ms,
          },
          verifiedFollowUps(review),
        )
        if (!started.ok || started.state !== 'existing') return
      }
    }

    function poll(): void {
      pending = check()
        .catch(() => undefined)
        .finally(() => {
          if (!signal.aborted) timer = setTimeout(poll, POLL_MS).unref()
        })
    }

    timer = setTimeout(poll, 0).unref()
    return async () => {
      lifetime.abort()
      clearTimeout(timer)
      await pending
    }
  }, 'bybit-quant: scheduled research reviews')
}
