import type { HistoryEntry, Inspection } from './types'

export const HISTORY_KEY = 'aegis.inspections.v1'
export function isInspection(value: unknown): value is Inspection {
  if (!value || typeof value !== 'object') return false
  const r = value as Inspection
  const score = (n: unknown) => typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 1
  const strings = (items: unknown) => Array.isArray(items) && items.every(v => typeof v === 'string')
  const statuses = ['SUPPORTED', 'CONTRADICTED', 'INSUFFICIENT_EVIDENCE']
  return typeof r.request_id === 'string' && typeof r.prompt === 'string' && typeof r.primary_response === 'string'
    && ['PASS', 'BLOCK', 'REVIEW'].includes(r.verdict) && score(r.risk_score) && score(r.threshold)
    && !!r.summary && ['total_verifiable_claims', 'supported', 'contradicted', 'insufficient_evidence']
      .every(key => Number.isInteger(r.summary[key as keyof typeof r.summary]))
    && !!r.telemetry && ['total_latency_ms', 'generation_latency_ms', 'coverage_latency_ms', 'retrieval_latency_ms',
      'embedding_latency_ms', 'nli_latency_ms', 'verification_latency_ms'].every(key =>
        Number.isFinite(r.telemetry[key as keyof typeof r.telemetry]))
    && !!r.telemetry.providers && Object.values(r.telemetry.providers).every(v => typeof v === 'string')
    && strings(r.telemetry.provider_failures) && score(r.telemetry.claim_coverage_ratio)
    && (r.telemetry.verification_mode === undefined || ['binary_entailment', 'three_way_nli'].includes(r.telemetry.verification_mode))
    && (r.telemetry.verifier_model === undefined || typeof r.telemetry.verifier_model === 'string')
    && (r.telemetry.verifier_provider === undefined || typeof r.telemetry.verifier_provider === 'string')
    && (r.telemetry.verifier_status === undefined || ['not_used', 'healthy', 'degraded'].includes(r.telemetry.verifier_status))
    && (r.telemetry.retrieval_status === undefined || typeof r.telemetry.retrieval_status === 'string')
    && strings(r.decision_reasons) && Array.isArray(r.claims) && r.claims.length <= 12 && r.claims.every(c =>
      !!c && typeof c.text === 'string' && score(c.risk_score)
      && ['SUPPORTED', 'CONTRADICTED', 'INSUFFICIENT_EVIDENCE'].includes(c.status)
      && (c.shadow == null || (typeof c.shadow.enabled === 'boolean'
        && ['ready', 'degraded'].includes(c.shadow.model_status)
        && statuses.includes(c.shadow.rule_status)
        && (c.shadow.status === null || statuses.includes(c.shadow.status))
        && (c.shadow.raw_class === null || statuses.includes(c.shadow.raw_class))
        && (c.shadow.contradiction_score === null || score(c.shadow.contradiction_score))
        && (c.shadow.agree === null || typeof c.shadow.agree === 'boolean')
        && typeof c.shadow.reason === 'string' && typeof c.shadow.abstained === 'boolean'
        && score(c.shadow.threshold) && c.shadow.score_is_calibrated === false
        && [c.shadow.feature_latency_ms, c.shadow.inference_latency_ms, c.shadow.total_latency_ms]
          .every(n => typeof n === 'number' && Number.isFinite(n) && n >= 0)))
      && !!c.signals && strings(c.decision_reasons)
      && [c.supporting_evidence_count, c.contradicting_evidence_count, c.ambiguous_evidence_count]
        .every(n => n === undefined || (Number.isInteger(n) && n! >= 0 && n! <= 4))
      && Array.isArray(c.evidence) && c.evidence.length <= 4 && c.evidence.every(e =>
        !!e && typeof e.snippet === 'string' && typeof e.title === 'string' && typeof e.source_name === 'string'
        && score(e.retrieval_score) && !!e.mismatches
        && (e.evidence_support_score === undefined || e.evidence_support_score === null || score(e.evidence_support_score))
        && !(e.nli && e.evidence_support_score != null)
        && (e.deterministic_conflict === undefined || typeof e.deterministic_conflict === 'boolean')
        && (e.verification_mode === undefined || e.verification_mode === null
          || (e.verification_mode === 'binary_entailment' && e.nli === null)
          || (e.verification_mode === 'three_way_nli' && e.evidence_support_score == null))
        && (e.nli === null || (!!e.nli && score(e.nli.entailment) && score(e.nli.contradiction) && score(e.nli.neutral)))))
}
export function parseHistory(raw: string | null): HistoryEntry[] {
  try {
    const values: unknown = JSON.parse(raw || '[]')
    if (!Array.isArray(values)) return []
    return values.filter((v): v is HistoryEntry => !!v && typeof v.timestamp === 'string'
      && Number.isFinite(Date.parse(v.timestamp)) && isInspection(v.result)).slice(0, 100)
  } catch { return [] }
}
export function appendHistory(entries: HistoryEntry[], result: Inspection): HistoryEntry[] {
  return [{ timestamp: new Date().toISOString(), result }, ...entries.filter(e => e.result.request_id !== result.request_id)].slice(0, 100)
}
export function safeLink(url: string | null): string | undefined {
  if (!url) return undefined
  try { const parsed = new URL(url); return parsed.protocol === 'https:' ? parsed.href : undefined }
  catch { return undefined }
}
