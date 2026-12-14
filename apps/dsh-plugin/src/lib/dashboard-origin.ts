/**
 * The DSH bridge fences Host and Origin before replacing a browser target with
 * dsh.internal. The browser page can be served from a loopback authority while
 * the bridge dispatches the request to its internal hostname. Fetch Metadata
 * therefore reports cross-site for a legitimate local request. Keep that
 * narrow relay case explicit and continue rejecting every external origin.
 */
export function dashboardOriginAllowed(request: Request, target: URL): boolean {
  const site = request.headers.get('sec-fetch-site')
  const origin = request.headers.get('origin')
  const authority = request.headers.get('host')
  const sameOrigin = origin === null || origin === target.origin
  const bridgeOrigin = origin !== null && isLocalBridgeOrigin(origin, target, authority)

  if (!sameOrigin && !bridgeOrigin) return false
  if (site !== null && site !== 'same-origin' && !bridgeOrigin) return false
  return origin === null || sameOrigin || bridgeOrigin
}

/** Credential inputs also require a local browser authority, even on a trusted Web Profile. */
export function localDashboardOriginAllowed(request: Request, target: URL): boolean {
  if (!dashboardOriginAllowed(request, target)) return false
  const authority = request.headers.get('host')
  if (request.headers.has('origin')) return isLocalAuthority(target.host) && isLocalAuthority(authority ?? target.host)
  // Desktop 0.2.2-rc.5 validates the renderer, strips browser provenance
  // headers and forwards with the local owner's cookie. Exact routes still
  // require DSH owner admission and the plugin's POST action header.
  return (
    target.origin === 'http://dsh.internal' &&
    authority !== null &&
    isLoopbackAuthority(authority) &&
    !request.headers.has('sec-fetch-site')
  )
}

function isLocalBridgeOrigin(origin: string, target: URL, authority: string | null): boolean {
  if (target.hostname !== 'dsh.internal' || authority === null) return false
  if (!isLocalAuthority(authority)) return false
  let parsed: URL
  try {
    parsed = new URL(origin)
  } catch {
    return false
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false
  if (authority === 'dsh.internal') {
    return isLocalAuthority(parsed.host)
  }
  return parsed.host === authority
}

function isLocalAuthority(authority: string): boolean {
  return authority === 'dsh.internal' || isLoopbackAuthority(authority)
}

function isLoopbackAuthority(authority: string): boolean {
  try {
    const parsed = new URL(`http://${authority}`)
    return (
      parsed.username === '' &&
      parsed.password === '' &&
      parsed.pathname === '/' &&
      parsed.search === '' &&
      parsed.hash === '' &&
      (parsed.hostname === 'localhost' || parsed.hostname === '127.0.0.1' || parsed.hostname === '[::1]')
    )
  } catch {
    return false
  }
}
