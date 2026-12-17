import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import fixtures from '../../../backend/benchmark_results/structured_verification/evaluation_final/demonstration_fixtures.json'
import { ResearchDemonstration } from './ResearchDemonstration'
import { StructuredResultDetails } from './StructuredResultDetails'
import type { StructuredResult } from '../types'
import { verificationReason } from './verificationReasons'

describe('v0.2 research demonstration', () => {
  it('renders with no backend, clearly identifying saved assisted records', () => {
    const html = renderToStaticMarkup(<ResearchDemonstration/>)
    expect(html).toContain('SAVED RESEARCH DEMONSTRATION')
    expect(html).toContain('not a fresh live check')
    expect(html).toContain('developer-assisted')
    expect(html).toContain('Historical retrieval time: Not recorded')
    expect(html).toContain('No backend or inference API')
    expect(html).toContain('Filter saved cases')
    expect(html.match(/role="option"/g)).toHaveLength(13)
    expect(html.match(/aria-selected="true"/g)).toHaveLength(1)
    expect(html).not.toContain('<select')
    expect(html).toContain('no production guardrail authority')
    expect(html).not.toContain('Verify claim with Wikidata')
    expect(html).not.toContain('PASS')
  })
  it('uses the thirteen unchanged historical outputs with traceable public sources', () => {
    expect(fixtures.cases).toHaveLength(13)
    expect(fixtures.network_requests).toBe(0)
    expect(new Set(fixtures.cases.map(r => r.result.parsed?.property_id))).toEqual(new Set(['P50', 'P36', 'P1619']))
    for (const row of fixtures.cases) {
      expect(row.replay_status_unchanged).toBe(true)
      expect(row.result.production_decision_authority).toBe(false)
      expect(row.original_retrieved_at).toBeNull()
      for (const statement of row.result.statements) {
        expect(new URL(statement.source_url).origin).toBe('https://www.wikidata.org')
      }
      const html = renderToStaticMarkup(<StructuredResultDetails result={row.result as unknown as StructuredResult}/>)
      expect(html).toContain(row.result.subject?.qid ?? 'Unresolved')
      expect(html).not.toContain('Production PASS')
    }
    const statuses = fixtures.cases.map(r => r.result.status)
    expect(statuses.filter(s => s === 'STRUCTURED_SUPPORTED')).toHaveLength(5)
    expect(statuses.filter(s => s === 'STRUCTURED_CONTRADICTED')).toHaveLength(2)
    expect(statuses.filter(s => s === 'STRUCTURED_INSUFFICIENT')).toHaveLength(6)
  })
  it('does not infer unknown explanations or conflate failures and contradictions', () => {
    expect(verificationReason('local_nli', 'SUPPORTED', 'new_unknown_code')[0]).toBe('REASON_UNAVAILABLE')
    expect(verificationReason('local_nli', 'SUPPORTED', undefined)[1]).toContain('Reason unavailable')
    expect(verificationReason('structured', 'STRUCTURED_ERROR', 'wikidata: maxlag')[0]).toBe('PROVIDER_UNAVAILABLE')
    expect(verificationReason('structured', 'STRUCTURED_UNSUPPORTED_RELATION', '')[0]).toBe('RELATION_UNSUPPORTED')
    expect(verificationReason('local_nli', 'INSUFFICIENT_EVIDENCE', 'conflicting_evidence')[0]).toBe('EVIDENCE_CONFLICT')
    expect(verificationReason('local_nli', 'INSUFFICIENT_EVIDENCE', 'no_evidence')[0]).toBe('EVIDENCE_NOT_FOUND')
    expect(verificationReason('structured', 'STRUCTURED_INSUFFICIENT', 'Object unresolved or ambiguous.')[0]).toBe('ENTITY_AMBIGUOUS')
  })
})
