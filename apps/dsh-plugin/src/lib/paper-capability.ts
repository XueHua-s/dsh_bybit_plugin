import { createLocalCapabilityProvider, localCapabilityScope, type LocalCapabilityScope } from './local-capability.js'

export type PaperConfiguration = Omit<LocalCapabilityScope, 'environment'> & { controlEnabled: boolean }

export function paperConfiguration(config: Record<string, unknown>): PaperConfiguration | undefined {
  if (config.paperControlEnabled !== undefined && typeof config.paperControlEnabled !== 'boolean')
    throw new Error('invalid_config')
  const present = ['paperCapabilitySocket', 'paperSessionId', 'paperBaseUrl'].some((key) => config[key] !== undefined)
  if (!present && config.paperControlEnabled !== true) return undefined
  const { socketPath, origin, sessionId } = localCapabilityScope(
    config.paperCapabilitySocket,
    config.paperBaseUrl ?? 'http://127.0.0.1:8766',
    config.paperSessionId,
    'internal_paper',
  )
  return { socketPath, origin, sessionId, controlEnabled: config.paperControlEnabled === true }
}

export function createPaperCapabilityProvider(scope: Omit<LocalCapabilityScope, 'environment'>) {
  return createLocalCapabilityProvider({ ...scope, environment: 'internal_paper' })
}
