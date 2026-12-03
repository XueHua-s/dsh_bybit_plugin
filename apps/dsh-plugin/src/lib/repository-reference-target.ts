import { REVIEWED_REPOSITORIES } from './reviewed-repositories.js'

/** Public Cordis/DSH post-commit event subset; no history reader or private Agent fields. */
export type RepositoryTargetEvents = {
  on?(name: 'session/event' | 'session/disposed', listener: (session: object, event?: unknown) => void): () => void
  effect(effect: () => void | (() => void), label?: string): void
}
type Scope = { targets: Set<string> }
const MAX_USER_CHARACTERS = 16_000
const object = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null
const escape = (value: string) => value.replace(/[.*+?^${}()|[\]\\]/gu, '\\$&')

/** Extract only repository identity. No symbols, strategy parameters, authorizations or messages are retained. */
export function explicitRepositoryTargets(text: string): Set<string> {
  const targets = new Set<string>()
  if (text.length > MAX_USER_CHARACTERS) return targets
  const withoutUrls = text.replace(/https?:\/\/[^\s<>"'`]+/giu, (raw) => {
    try {
      const url = new URL(raw.replace(/[),.;。；，）]+$/u, ''))
      if (url.protocol === 'https:' && url.hostname === 'github.com' && !url.port && !url.username && !url.password) {
        const owner = /^\/([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+)(?:\/|$)/u.exec(url.pathname)?.[1]
        if (owner !== undefined) targets.add(owner.toLowerCase())
      }
    } catch {
      /* An unparseable URL cannot establish a target. */
    }
    return ' '
  })
  for (const repository of REVIEWED_REPOSITORIES) {
    const canonical = repository.repository.toLowerCase()
    const short = repository.repository.split('/')[1]
    const names = short === undefined ? [canonical] : [canonical, short]
    if (
      names.some((name) => new RegExp(`(?<![A-Za-z0-9_./-])${escape(name)}(?![A-Za-z0-9_./-])`, 'iu').test(withoutUrls))
    )
      targets.add(canonical)
  }
  return targets
}

/** A current user-message intent fence for this read-only tool, not an execution-authorization service. */
export function createRepositoryTargetGuard(ctx: RepositoryTargetEvents) {
  let scopes = new WeakMap<object, Scope>()
  let active = true
  if (ctx.on !== undefined)
    ctx.effect(() => {
      const stopEvents = ctx.on?.('session/event', (session, value) => {
        if (!active) return
        const event = object(value)
        if (event?.type === 'turn/start') {
          scopes.set(session, { targets: new Set() })
          return
        }
        if (event?.type === 'turn/end') {
          scopes.delete(session)
          return
        }
        if (event?.type !== 'user/message' || !scopes.has(session)) return
        const message = object(event.data)
        if (message?.role !== 'user' || object(message.source)?.kind !== 'user' || !Array.isArray(message.content))
          return
        let text = ''
        for (const block of message.content) {
          const item = object(block)
          if (item?.type === 'text' && typeof item.text === 'string') text += `${item.text}\n`
          if (text.length > MAX_USER_CHARACTERS) break
        }
        // Latest actual user steering replaces intent. Skill/tool/system contexts never update it.
        scopes.set(session, { targets: explicitRepositoryTargets(text) })
      })
      const stopDisposed = ctx.on?.('session/disposed', (session) => {
        scopes.delete(session)
      })
      return () => {
        active = false
        stopEvents?.()
        stopDisposed?.()
        scopes = new WeakMap()
      }
    }, 'repository-reference user target')
  return {
    forAgent(agent: unknown): ReadonlySet<string> | undefined {
      if (!active) return undefined
      const handle = object(agent),
        session = object(handle?.session)
      if (handle === null || session === null || typeof handle.id !== 'string' || handle.id !== session.id)
        return undefined
      const targets = scopes.get(session)?.targets
      return targets === undefined || targets.size === 0 ? undefined : new Set(targets)
    },
  }
}
