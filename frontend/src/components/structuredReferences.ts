export function structuredReferenceLabel(references: unknown[]): string {
  if (!references.length) return 'Unreferenced Wikidata statement.'
  const properties = references.flatMap(reference => {
    if (!reference || typeof reference !== 'object' || !('snaks' in reference) || !reference.snaks || typeof reference.snaks !== 'object') return ['unknown']
    return Object.keys(reference.snaks)
  })
  if (properties.length && properties.every(property => property === 'P143' || property === 'P813')) {
    return 'Externally unreferenced Wikidata statement: import/retrieval records only.'
  }
  return 'Reference records attached; their sources have not been independently checked.'
}
