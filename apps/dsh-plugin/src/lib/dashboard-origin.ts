/** The DSH bridge fences Host and Origin before replacing a browser target with dsh.internal. */
export function dashboardOriginAllowed(request: Request, target: URL): boolean {
  const site = request.headers.get('sec-fetch-site')
  if (site !== null && site !== 'same-origin') return false
  const origin = request.headers.get('origin')
  if (origin === null || origin === target.origin) return true
  const authority = request.headers.get('host')
  return (
    target.hostname === 'dsh.internal' &&
    authority !== null &&
    (origin === `http://${authority}` || origin === `https://${authority}`)
  )
}
