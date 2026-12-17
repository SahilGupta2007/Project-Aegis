export type Verdict = 'PASS' | 'BLOCK' | 'REVIEW'
export type ClaimStatus = 'SUPPORTED' | 'CONTRADICTED' | 'INSUFFICIENT_EVIDENCE'
export interface NLI { entailment: number; contradiction: number; neutral: number }
export type VerificationMode = 'binary_entailment' | 'three_way_nli'
export interface ShadowDiagnostic {
  enabled: boolean; model_status: 'ready' | 'degraded'; rule_status: ClaimStatus;
  status: ClaimStatus | null; raw_class: ClaimStatus | null; contradiction_score: number | null;
  abstained: boolean; threshold: number; score_is_calibrated: false;
  model_version: string | null; feature_schema_version: string | null; feature_order_sha256?: string | null;
  agree: boolean | null; disagreement_type: string | null; reason: string; error_code: string | null;
  feature_latency_ms: number; inference_latency_ms: number; total_latency_ms: number;
}
export interface Evidence {
  source_name: string; title: string; url: string | null; snippet: string;
  independent: boolean; retrieval_score: number; ranking_method: string;
  nli: NLI | null; verifier_error: string | null; mismatches: Record<string, boolean>;
  evidence_support_score?: number | null; verification_mode?: VerificationMode | null;
  deterministic_conflict?: boolean;
  passage_classification?: 'supporting' | 'conflicting' | 'ambiguous' | null;
  temporal_mismatch?: 'past_tenure' | 'different_incumbent' | 'ambiguous_past_tenure' | null;
}
export interface Claim {
  claim_id: string; text: string; status: ClaimStatus; risk_score: number;
  rule_status?: ClaimStatus | null; shadow?: ShadowDiagnostic | null;
  source_sentence_index?: number | null; source_quote?: string | null; contextualized?: boolean;
  score_is_calibrated: boolean; verification_method: string;
  contradiction_strength?: number; supporting_evidence_count?: number;
  contradicting_evidence_count?: number; ambiguous_evidence_count?: number;
  signals: Record<string, number | boolean>; decision_reasons: string[]; evidence: Evidence[];
}
export interface Telemetry {
  extraction_mode?: 'standard' | 'contextual'; contextualization_used?: boolean;
  retry_count?: number; coverage_warning?: boolean; grounding_warning?: boolean; extraction_failure?: boolean;
  shadow_model_status?: 'disabled' | 'ready' | 'degraded'; learned_verifier_status?: string;
  shadow_claims_evaluated?: number; shadow_agreements?: number; shadow_disagreements?: number;
  shadow_agreement_rate?: number | null; shadow_supported_count?: number; shadow_contradicted_count?: number;
  shadow_insufficient_count?: number; rule_vs_shadow_conflict_count?: number;
  shadow_feature_latency_ms?: number; shadow_inference_latency_ms?: number; shadow_total_latency_ms?: number;
  verification_mode?: VerificationMode; verifier_provider?: string; verifier_model?: string;
  verifier_degraded?: boolean; verifier_status?: 'not_used' | 'healthy' | 'degraded';
  embedding_provider?: 'huggingface' | 'cloudflare'; embedding_model?: string;
  embedding_pooling?: string | null; embedding_dimension?: number; embedding_status?: string;
  retrieval_provider?: string; retrieval_status?: string;
  retrieval_ranking?: 'not_used' | 'embedding' | 'lexical_fallback'; ranking_latency_ms?: number;
  total_latency_ms: number; generation_latency_ms: number; coverage_latency_ms: number;
  retrieval_latency_ms: number; embedding_latency_ms: number; nli_latency_ms: number;
  verification_latency_ms: number; claim_coverage_warning: boolean; claim_coverage_ratio: number;
  contextualized_claim_count?: number;
  claim_limit_reached: boolean; providers: Record<string, string>; provider_failures: string[];
}
export interface Inspection {
  verdict_authority?: 'rules';
  request_id: string; prompt: string; threshold: number; primary_response: string; verdict: Verdict;
  risk_score: number; score_is_calibrated: boolean; risk_score_kind: string; decision_reasons: string[];
  claims: Claim[]; summary: { total_verifiable_claims: number; supported: number; contradicted: number; insufficient_evidence: number };
  telemetry: Telemetry;
}
export interface HistoryEntry { timestamp: string; result: Inspection }
export interface Health { status: string; providers: Record<string, string>; provider_status_kind: string;
  verifier_provider?: string;
  verifier_model?: string;
  embedding_fallback?: 'lexical' | 'none';
  structured_verification_enabled?: boolean;
  experimental_local_nli_enabled?: boolean;
  experimental_structured_enabled?: boolean;
  embedding_provider?: 'huggingface' | 'cloudflare'; embedding_model?: string;
  embedding_pooling?: string | null; embedding_dimension?: number;
  provider_observations?: Record<string, { status: 'healthy' | 'degraded' | 'unavailable'; code: string; observed_at: string }>;
}

export interface ExperimentalInspection {
  retrieval_strategy?: 'baseline' | 'candidate_v1';
  production_decision_authority: false; model_id: string; primary_response: string;
  extraction_mode: string; extraction_warning: boolean; embedding_status: string;
  provider_failures: string[]; latency_ms: Record<string, number>;
  claims: Array<{ text: string; experimental_status: string; reason: string; provider_status?: string;
    retrieval_diagnostics?: { queries: string[]; candidate_count: number; relevant_count: number; error?: string;
      candidates: Array<{ snippet: string; title: string; url?: string | null; reason: string; selected: boolean; retrieval_score: number }> };
    evidence: Array<{ snippet: string; title?: string; url?: string | null; retrieval_score?: number;
      local_nli?: { entailment_score: number; contradiction_score: number; neutral_score: number;
        tokenization_ms?: number; inference_ms?: number } }> }>;
}

export interface StructuredResult {
  claim: string; status: string; reason: string; production_decision_authority: false; latency_ms: number;
  parsed: { subject: string; property_id: string; value: string; negated: boolean; year: number | null } | null;
  subject: { qid: string; label: string; description?: string; url: string } | null;
  object: { qid?: string; label?: string; value?: string; url?: string } | null;
  has_statement_reference: boolean;
  candidates: Record<string, Array<{ qid: string; label: string; description?: string; claim: string }>>;
  statements: Array<{ id: string; rank: string; value: unknown; qualifiers: unknown; references: unknown[];
    has_reference: boolean; applicability: string; source_url: string; matches: boolean }>;
}
export interface StructuredInspection {
  request_id: string; production_decision_authority: false; primary_response: string; extraction_mode: string;
  extraction_warning: boolean; latency_ms: number; provider_accounting: Record<string, number>;
  claims: Array<{ structured: StructuredResult; nli: ExperimentalInspection | null; combined_status: string; disagreement: boolean }>;
}
