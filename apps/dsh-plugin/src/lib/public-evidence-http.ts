const BODY_LIMIT = 128 * 1024
const REQUEST_MS = 5_000

/** Read exact bytes from a caller-owned public origin. Never follow redirects or send credentials. */
export async function readPublicEvidence(
  url: URL,
  mediaTypes: readonly string[],
  parent?: AbortSignal,
): Promise<Buffer> {
  if (url.protocol !== 'https:' || url.username !== '' || url.password !== '')
    throw new Error('public_evidence_url_rejected')
  const timeout = AbortSignal.timeout(REQUEST_MS)
  const signal = parent === undefined ? timeout : AbortSignal.any([parent, timeout])
  signal.throwIfAborted()
  const response = await fetch(url, {
    signal,
    redirect: 'error',
    credentials: 'omit',
    headers: { accept: mediaTypes.join(', ') },
  })
  const mediaType = response.headers.get('content-type')?.split(';')[0]?.trim().toLowerCase()
  const length = response.headers.get('content-length')
  if (
    !response.ok ||
    response.redirected ||
    response.body === null ||
    mediaType === undefined ||
    !mediaTypes.includes(mediaType) ||
    (length !== null && (!/^\d+$/u.test(length) || Number(length) > BODY_LIMIT))
  ) {
    void response.body?.cancel().catch(() => undefined)
    throw new Error('public_evidence_response_rejected')
  }
  const reader = response.body.getReader()
  const chunks: Uint8Array[] = []
  let size = 0
  try {
    while (true) {
      const chunk = await reader.read()
      signal.throwIfAborted()
      if (chunk.done) return Buffer.concat(chunks, size)
      size += chunk.value.byteLength
      if (size > BODY_LIMIT) throw new Error('public_evidence_response_too_large')
      chunks.push(chunk.value)
    }
  } catch (error: unknown) {
    void reader.cancel().catch(() => undefined)
    throw error
  } finally {
    reader.releaseLock()
  }
}
