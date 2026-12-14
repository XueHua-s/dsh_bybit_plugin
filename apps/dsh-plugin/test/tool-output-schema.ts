export function matchesOutputSchema(schema: Record<string, unknown>, value: unknown): boolean {
  if (Array.isArray(schema.oneOf)) {
    return schema.oneOf.filter((branch) => matchesOutputSchema(branch as Record<string, unknown>, value)).length === 1
  }
  if (schema.const !== undefined && schema.const !== value) return false
  if (Array.isArray(schema.enum) && !schema.enum.includes(value)) return false
  if (schema.type === 'null') return value === null
  if (schema.type === 'integer') return Number.isInteger(value)
  if (schema.type === 'array') {
    return (
      Array.isArray(value) && value.every((item) => matchesOutputSchema(schema.items as Record<string, unknown>, item))
    )
  }
  if (schema.type !== 'object') return typeof value === schema.type
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false
  const record = value as Record<string, unknown>
  const properties = schema.properties as Record<string, Record<string, unknown>>
  return (
    (schema.required as string[]).every((key) => Object.hasOwn(record, key)) &&
    Object.entries(record).every(
      ([key, item]) => Object.hasOwn(properties, key) && matchesOutputSchema(properties[key] ?? {}, item),
    )
  )
}
