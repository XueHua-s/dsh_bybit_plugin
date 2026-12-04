let directPaths: ReadonlySet<string> = new Set()

/** Only the explicit direct lookup gets extra files; team/scheduled phases retain their four anchors. */
export async function withDirectReferenceFiles<T>(paths: readonly string[], run: () => Promise<T>): Promise<T> {
  const before = directPaths
  directPaths = new Set(paths)
  try {
    return await run()
  } finally {
    directPaths = before
  }
}
export function isDirectReferenceFixturePath(path: string): boolean {
  return directPaths.has(path)
}
