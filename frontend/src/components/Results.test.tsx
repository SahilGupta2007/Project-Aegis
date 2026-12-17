import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { Results } from './Results'
import { passagePresentation } from '../passageClassification'
import { Diagnostics } from './Diagnostics'
import { isInspection, parseHistory } from '../history'
import type { Inspection } from '../types'

function fixture(): Inspection {
  return {
    request_id: 'test', prompt: 'Tower', threshold: 0.75, primary_response: 'The tower opened in 1889.',
    verdict: 'PASS', risk_score: 0.02, score_is_calibrated: false,
    risk_score_kind: 'heuristic_review_priority', decision_reasons: ['Supported by retrieved evidence'],
    summary: { total_verifiable_claims: 1, supported: 1, contradicted: 0, insufficient_evidence: 0 },
    telemetry: {
      verification_mode: 'binary_entailment', verifier_provider: 'huggingface',
      verifier_model: 'facebook/bart-large-mnli', verifier_degraded: false, verifier_status: 'healthy',
      retrieval_provider: 'wikipedia', retrieval_status: 'healthy', total_latency_ms: 10,
      generation_latency_ms: 1, coverage_latency_ms: 1, retrieval_latency_ms: 1,
      embedding_latency_ms: 1, nli_latency_ms: 1, verification_latency_ms: 1,
      claim_coverage_warning: false, claim_coverage_ratio: 1, claim_limit_reached: false,
      providers: {}, provider_failures: [],
    },
    claims: [{
      claim_id: 'claim-1', text: 'The tower opened in 1889.', status: 'SUPPORTED', risk_score: 0.02,
      score_is_calibrated: false, verification_method: 'remote_binary_entailment_with_deterministic_checks_v1',
      supporting_evidence_count: 1, contradicting_evidence_count: 0, ambiguous_evidence_count: 0,
      signals: {}, decision_reasons: ['High evidence support'], evidence: [{
        source_name: 'Wikipedia', title: 'Tower', url: 'https://en.wikipedia.org/wiki/Tower',
        snippet: 'The tower opened in 1889.', independent: true, retrieval_score: 0.9,
        ranking_method: 'embedding', nli: null, evidence_support_score: 0.98,
        verification_mode: 'binary_entailment', verifier_error: null, mismatches: {},
      }],
    }],
  }
}

describe('verifier capability rendering and storage', () => {
  it('identifies Cloudflare embedding diagnostics separately from HF BART', () => {
    const result = fixture()
    result.telemetry.embedding_provider = 'cloudflare'
    result.telemetry.embedding_model = '@cf/baai/bge-small-en-v1.5'
    result.telemetry.embedding_pooling = 'mean'
    result.telemetry.embedding_status = 'healthy'
    result.telemetry.providers = { cloudflare_embeddings: 'healthy', huggingface_nli: 'http_402' }
    result.telemetry.provider_failures = ['huggingface_nli: http_402']
    const html = renderToStaticMarkup(<Diagnostics result={result}/>)
    expect(html).toContain('Embeddings: Cloudflare')
    expect(html).toContain('mean pooling')
    expect(html).toContain('healthy')
    expect(renderToStaticMarkup(<Results result={result}/>)).toContain('huggingface_nli: http_402')
  })
  it('shows an intentional loading state without an issued verdict', () => {
    const html = renderToStaticMarkup(<Results result={null} loading/>)
    expect(html).toContain('Inspection in progress')
    expect(html).toContain('No verdict has been issued')
    expect(html).not.toContain('verdict-pass')
  })
  it('surfaces extraction uncertainty and no-evidence states', () => {
    const result = fixture()
    result.verdict = 'REVIEW'
    result.telemetry.extraction_failure = true
    result.telemetry.grounding_warning = true
    result.claims[0].evidence = []
    const html = renderToStaticMarkup(<Results result={result}/>)
    expect(html).toContain('Extraction uncertainty')
    expect(html).toContain('Claim grounding warning')
    expect(html).toContain('No source passages retrieved')
    expect(html).toContain('verdict-review')
  })
  it('keeps production PASS visible when shadow contradicts, and stores optional diagnostics', () => {
    const result = fixture()
    result.claims[0].shadow = {
      enabled: true, model_status: 'ready', rule_status: 'SUPPORTED', status: 'CONTRADICTED',
      raw_class: 'CONTRADICTED', contradiction_score: 0.8, abstained: false, threshold: 0.7,
      score_is_calibrated: false, model_version: 'frozen', feature_schema_version: 'scifact-aggregate-v1',
      agree: false, disagreement_type: 'RULE_SUPPORTED_SHADOW_CONTRADICTED', reason: 'Observed comparison.',
      error_code: null, feature_latency_ms: 0.1, inference_latency_ms: 0.5, total_latency_ms: 0.7,
    }
    const html = renderToStaticMarkup(<Results result={result}/>)
    expect(html).toContain('verdict-pass')
    expect(html).toContain('DISAGREEMENT')
    expect(html).toContain('Shadow only — does not affect guardrail decision')
    expect(parseHistory(JSON.stringify([{ timestamp: '2026-10-07', result }]))).toHaveLength(1)
    delete result.claims[0].shadow
    expect(parseHistory(JSON.stringify([{ timestamp: '2026-10-07', result }]))).toHaveLength(1)
  })
  it('renders binary support without invented NLI labels', () => {
    const result = fixture()
    result.claims[0].signals = { max_entailment: 0, max_contradiction: 0, max_neutral: 0 }
    const html = renderToStaticMarkup(<Results result={result}/>)
    expect(html).toContain('Evidence Support: 0.98')
    expect(html).toContain('Verification mode: Binary entailment')
    expect(html).toContain('facebook/bart-large-mnli')
    expect(html).not.toContain('Neutral ')
    expect(html).not.toContain('Contradiction ')
    expect(html).not.toContain('max_neutral')
    expect(html).toContain('one source page')
    expect(isInspection(result)).toBe(true)
    expect(parseHistory(JSON.stringify([{ timestamp: '2026-09-18', result }]))).toHaveLength(1)
  })
  it('renders local ONNX scores and lexical fallback provenance', () => {
    const result = fixture()
    result.telemetry.verification_mode = 'three_way_nli'
    result.telemetry.verifier_provider = 'local_onnx'
    result.telemetry.retrieval_ranking = 'lexical_fallback'
    result.telemetry.provider_failures = ['cloudflare_embeddings: connection_failed']
    const e = result.claims[0].evidence[0]
    e.verification_mode = 'three_way_nli'
    e.evidence_support_score = null
    e.nli = { entailment: 0.95, contradiction: 0.03, neutral: 0.02 }
    const html = renderToStaticMarkup(<Results result={result}/>)
    expect(html).toContain('Local ONNX')
    expect(html).toContain('ranked by local lexical overlap')
    expect(html).toContain('cloudflare_embeddings: connection_failed')
    expect(html).toContain('aria-label="Three-way NLI scores"')
    for (const [label, score] of [['Entailment', '0.95'], ['Contradiction', '0.03'], ['Neutral', '0.02']]) {
      expect(html).toContain(`>${label}<`)
      expect(html).toContain(`>${score}<`)
    }
    expect(html).not.toContain('Evidence Support:')
    expect(isInspection(result)).toBe(true)
  })
  it('renders answer, claim, and passage nodes and keeps paraphrased claims selectable', () => {
    const result = fixture()
    result.claims.push({ ...result.claims[0], claim_id: 'claim-2', text: 'Visitors were first admitted during the exposition.' })
    const html = renderToStaticMarkup(<Results result={result} onWikidata={() => {}}/>)
    expect(html).toContain('Inspect inline claim 1: The tower opened in 1889')
    expect(html).not.toContain('Inspect inline claim 2')
    expect(html).toContain('data-graph-node="answer"')
    expect(html).toContain('data-graph-node="claim-1"')
    expect(html).toContain('data-graph-node="source-0-0"')
    expect(html).toContain('aria-label="Claim 2: Visitors were first admitted during the exposition."')
    expect(html).toContain('aria-label="Claim 1 evidence"')
    expect(html).not.toContain('aria-label="Claim 2 evidence"')
    expect(html).toContain('Check in Wikidata')
  })
  it('keeps punctuation inside an inline keyboard control before the marker', () => {
    const html = renderToStaticMarkup(<Results result={fixture()}/>)
    expect(html).toContain('<span role="button" tabindex="0" class="inline-claim')
    expect(html).toContain('The tower opened in 1889.<sup>[1]</sup></span>')
  })
  it('uses backend passage classifications, including temporal conflicts despite raw entailment', () => {
    const result = fixture()
    const evidence = result.claims[0].evidence[0]
    evidence.passage_classification = 'conflicting'
    evidence.temporal_mismatch = 'past_tenure'
    evidence.nli = { entailment: 0.99, contradiction: 0.005, neutral: 0.005 }
    result.claims[0].supporting_evidence_count = 0
    result.claims[0].contradicting_evidence_count = 1
    const html = renderToStaticMarkup(<Results result={result}/>)
    expect(html).toContain('source-bad')
    expect(html).toContain('passage-label bad">Conflicting')
    expect(html).toContain('1 conflicting')
    expect(html).toContain('Temporal mismatch: past tenure')
    evidence.passage_classification = undefined
    evidence.nli = { entailment: 0.005, contradiction: 0.99, neutral: 0.005 }
    expect(passagePresentation(evidence).tone).toBe('idle')
  })
  it('rejects corrupted scores or mixed binary/three-way payloads', () => {
    const result = fixture()
    result.claims[0].evidence[0].evidence_support_score = 2
    expect(isInspection(result)).toBe(false)
    result.claims[0].evidence[0].evidence_support_score = 0.9
    result.claims[0].evidence[0].nli = { entailment: 0.9, contradiction: 0.05, neutral: 0.05 }
    expect(isInspection(result)).toBe(false)
  })
  it('renders verifier failure and escaped evidence text', () => {
    const result = fixture()
    result.telemetry.verifier_status = 'degraded'
    result.telemetry.verifier_degraded = true
    result.telemetry.provider_failures = ['huggingface_nli: timeout']
    result.claims[0].evidence[0].evidence_support_score = null
    result.claims[0].evidence[0].verifier_error = 'timeout'
    result.claims[0].evidence[0].snippet = '<script>alert(1)</script>'
    const html = renderToStaticMarkup(<Results result={result}/>)
    expect(html).toContain('Verifier unavailable: timeout')
    expect(html).toContain('&lt;script&gt;')
    expect(html).not.toContain('<script>')
  })
})
