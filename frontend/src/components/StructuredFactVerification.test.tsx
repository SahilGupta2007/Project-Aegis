import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { StructuredFactVerification } from './StructuredFactVerification'
import { structuredReferenceLabel } from './structuredReferences'

describe('structured verification diagnostics', () => {
  it('keeps Wikidata authority and opt-in status explicit', () => {
    const html = renderToStaticMarkup(<StructuredFactVerification enabled={false} prompt="Question?" claim="" setClaim={() => {}}/>)
    expect(html).toContain('no production guardrail authority')
    expect(html).toContain('WIKIDATA COMPANION')
    expect(html).not.toContain('DEV ONLY')
    expect(html).toContain('AEGIS_STRUCTURED_VERIFICATION_ENABLED')
    expect(html).toContain('disabled=""')
  })
  it('offers reuse without another generation call', () => {
    const html = renderToStaticMarkup(<StructuredFactVerification enabled prompt="" claim="Book was written by Author." setClaim={() => {}} suggestions={['Book was written by Author.']}/>)
    expect(html).toContain('Reuse extracted claim 1')
    expect(html).toContain('Verify with Wikidata')
    expect(html).toContain('Statement inspector')
    expect(html).toContain('Opening Years')
    expect(html).toContain('no generation request')
    expect(html).toContain('Compare with local NLI')
  })
  it('does not present Wikimedia imports as external source references', () => {
    expect(structuredReferenceLabel([])).toBe('Unreferenced Wikidata statement.')
    expect(structuredReferenceLabel([{ snaks: { P143: [], P813: [] } }])).toContain('Externally unreferenced')
    expect(structuredReferenceLabel([{ snaks: { P854: [] } }])).toContain('not been independently checked')
  })
})
