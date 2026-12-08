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
    return (
      parsed.hostname === 'dsh.internal' ||
      parsed.hostname === 'localhost' ||
      parsed.hostname === '127.0.0.1' ||
      parsed.hostname === '::1'
    )
  }
  return parsed.host === authority
}

function isLocalAuthority(authority: string): boolean {
  try {
    const parsed = new URL(`http://${authority}`)
    return (
      parsed.hostname === 'dsh.internal' ||
      parsed.hostname === 'localhost' ||
      parsed.hostname === '127.0.0.1' ||
      parsed.hostname === '::1'
    )
  } catch {
    return false
  }
}
