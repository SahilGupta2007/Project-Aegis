import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ExperimentalLocalNLI } from './ExperimentalLocalNLI'

describe('experimental local-NLI card', () => {
  it('labels its lack of production authority and disabled state', () => {
    const html = renderToStaticMarkup(<ExperimentalLocalNLI prompt="Question?" availability="disabled" />)
    expect(html).toContain('not the production guardrail decision')
    expect(html).toContain('Disabled')
    expect(html).toContain('disabled in backend development configuration')
    expect(html).toContain('disabled=""')
  })

  it('offers a separate action only when enabled', () => {
    const html = renderToStaticMarkup(<ExperimentalLocalNLI prompt="Question?" availability="enabled" />)
    expect(html).toContain('Run experimental inspection')
    expect(html).not.toContain('disabled=""')
  })

  it('distinguishes an unreachable backend from a disabled feature', () => {
    const html = renderToStaticMarkup(<ExperimentalLocalNLI prompt="Question?" availability="unreachable" />)
    expect(html).toContain('Backend unreachable')
    expect(html).not.toContain('Status: Disabled')
    expect(html).toContain('disabled=""')
  })
})
