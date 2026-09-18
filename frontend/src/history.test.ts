import { describe, expect, it } from 'vitest'
import { appendHistory, parseHistory, safeLink } from './history'
import type { Inspection } from './types'

const result = {
  request_id: 'test', prompt: 'Tower', primary_response: 'A tower.', verdict: 'REVIEW', threshold: 0.75,
  risk_score: 0.5, score_is_calibrated: false, risk_score_kind: 'heuristic_review_priority', claims: [], decision_reasons: [],
  summary: { total_verifiable_claims: 0, supported: 0, contradicted: 0, insufficient_evidence: 0 },
  telemetry: { total_latency_ms: 10, generation_latency_ms: 1, coverage_latency_ms: 1, retrieval_latency_ms: 1,
    embedding_latency_ms: 1, nli_latency_ms: 1, verification_latency_ms: 1,
    claim_coverage_ratio: 1, providers: {}, provider_failures: [] },
} as unknown as Inspection

describe('bounded browser history', () => {
  it('recovers from corrupted or incompatible storage', () => {
    expect(parseHistory('{broken')).toEqual([])
    expect(parseHistory('{"value":1}')).toEqual([])
    expect(parseHistory('[{"timestamp":"2026-01-01","result":{}}]')).toEqual([])
    expect(parseHistory(null)).toEqual([])
  })
  it('keeps the newest 100 and deduplicates request IDs', () => {
    let history = appendHistory([], result)
    for (let i = 0; i < 110; i++) history = appendHistory(history, { ...result, request_id: `test-${i}` })
    expect(history).toHaveLength(100)
    expect(history[0].result.request_id).toBe('test-109')
    history = appendHistory(history, history[0].result)
    expect(history).toHaveLength(100)
    expect(parseHistory(JSON.stringify(history))).toHaveLength(100)
  })
  it('rejects executable source URLs', () => {
    expect(safeLink('javascript:alert(1)')).toBeUndefined()
    expect(safeLink('data:text/html,hello')).toBeUndefined()
    expect(safeLink(null)).toBeUndefined()
    expect(safeLink('https://en.wikipedia.org/wiki/Tower')).toBe('https://en.wikipedia.org/wiki/Tower')
  })
})
