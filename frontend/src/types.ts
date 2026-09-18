export type Verdict = 'PASS' | 'BLOCK' | 'REVIEW'
export type ClaimStatus = 'SUPPORTED' | 'CONTRADICTED' | 'INSUFFICIENT_EVIDENCE'
export interface NLI { entailment: number; contradiction: number; neutral: number }
export type VerificationMode = 'binary_entailment' | 'three_way_nli'
export interface Evidence {
  source_name: string; title: string; url: string | null; snippet: string;
  independent: boolean; retrieval_score: number; ranking_method: string;
  nli: NLI | null; verifier_error: string | null; mismatches: Record<string, boolean>;
  evidence_support_score?: number | null; verification_mode?: VerificationMode | null;
  deterministic_conflict?: boolean;
}
export interface Claim {
  claim_id: string; text: string; status: ClaimStatus; risk_score: number;
  score_is_calibrated: boolean; verification_method: string;
  contradiction_strength?: number; supporting_evidence_count?: number;
  contradicting_evidence_count?: number; ambiguous_evidence_count?: number;
  signals: Record<string, number | boolean>; decision_reasons: string[]; evidence: Evidence[];
}
export interface Telemetry {
  verification_mode?: VerificationMode; verifier_provider?: string; verifier_model?: string;
  verifier_degraded?: boolean; verifier_status?: 'not_used' | 'healthy' | 'degraded';
  retrieval_provider?: string; retrieval_status?: string;
  total_latency_ms: number; generation_latency_ms: number; coverage_latency_ms: number;
  retrieval_latency_ms: number; embedding_latency_ms: number; nli_latency_ms: number;
  verification_latency_ms: number; claim_coverage_warning: boolean; claim_coverage_ratio: number;
  claim_limit_reached: boolean; providers: Record<string, string>; provider_failures: string[];
}
export interface Inspection {
  request_id: string; prompt: string; threshold: number; primary_response: string; verdict: Verdict;
  risk_score: number; score_is_calibrated: boolean; risk_score_kind: string; decision_reasons: string[];
  claims: Claim[]; summary: { total_verifiable_claims: number; supported: number; contradicted: number; insufficient_evidence: number };
  telemetry: Telemetry;
}
export interface HistoryEntry { timestamp: string; result: Inspection }
export interface Health { status: string; providers: Record<string, string>; provider_status_kind: string }
