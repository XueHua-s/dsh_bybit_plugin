import { REVIEWED_REPOSITORIES } from './reviewed-repositories.js'
import { parseSourceLocator, type RepositoryTargets, type SourceLocator } from './repository-source-locator.js'

/** Public Cordis/DSH post-commit event subset; no history reader or private Agent fields. */
export type RepositoryTargetEvents = {
  on?(name: 'session/event' | 'session/disposed', listener: (session: object, event?: unknown) => void): () => void
  effect(effect: () => void | (() => void), label?: string): void
}
type Scope = { targets: RepositoryTargets }
const MAX_USER_CHARACTERS = 16_000
const object = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null
const escape = (value: string) => value.replace(/[.*+?^${}()|[\]\\]/gu, '\\$&')

/** Parse identity and reliable file targets once; retain no URL query or conversation text. */
function sourceTargets(text: string): RepositoryTargets {
  const targets = new Set<string>()
  const locators: Array<SourceLocator & { location?: string }> = []
  if (text.length > MAX_USER_CHARACTERS) return targets
  const withoutUrls = text.replace(/https?:\/\/[^\s<>"'`]+/giu, (raw) => {
    const parsed = parseSourceLocator(raw.replace(/[),.;。；，）]+$/u, ''))
    if (parsed.repository !== undefined) {
      targets.add(parsed.repository.toLowerCase())
      if ('revision' in parsed && parsed.revision !== undefined) locators.push(parsed)
      else if ('location' in parsed && parsed.location !== undefined)
        locators.push({ repository: parsed.repository, location: parsed.location })
    }
    return ' '
  })
  if (locators.length > 32) return new Set()
  for (const repository of REVIEWED_REPOSITORIES) {
    const canonical = repository.repository.toLowerCase()
    const short = repository.repository.split('/')[1]
    const names = short === undefined ? [canonical] : [canonical, short]
    if (
      names.some((name) => new RegExp(`(?<![A-Za-z0-9_./-])${escape(name)}(?![A-Za-z0-9_./-])`, 'iu').test(withoutUrls))
    )
      targets.add(canonical)
  }
  return Object.assign(targets, { locators })
}

/** Compatibility identity view; exact file constraints are carried privately by the guard. */
export function explicitRepositoryTargets(text: string): Set<string> {
  return new Set(sourceTargets(text))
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
        scopes.set(session, { targets: sourceTargets(text) })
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
    forAgent(agent: unknown): RepositoryTargets | undefined {
      if (!active) return undefined
      const handle = object(agent),
        session = object(handle?.session)
      if (handle === null || session === null || typeof handle.id !== 'string' || handle.id !== session.id)
        return undefined
      const targets = scopes.get(session)?.targets
      return targets === undefined || targets.size === 0
        ? undefined
        : Object.assign(new Set(targets), { locators: targets.locators ?? [] })
    },
  }
}
