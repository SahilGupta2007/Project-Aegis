from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Score = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
ClaimStatus = Literal["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"]
Verdict = Literal["PASS", "BLOCK", "REVIEW"]
VerificationMode = Literal["binary_entailment", "three_way_nli"]
ExtractionMode = Literal["standard", "contextual"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class InspectRequest(StrictModel):
    prompt: str = Field(min_length=1, max_length=6000)
    threshold: Score = 0.75
    context: str | None = Field(None, max_length=12000)


class AtomicClaim(StrictModel):
    text: str = Field(min_length=1, max_length=600)
    verifiable: bool
    claim_type: Literal["factual", "opinion", "creative", "conversational"]
    source_sentence_index: int | None = Field(ge=0)
    source_quote: str | None = Field(min_length=1, max_length=180)
    contextualized: bool


class StandardAtomicClaim(StrictModel):
    text: str = Field(min_length=1, max_length=600)
    verifiable: bool
    claim_type: Literal["factual", "opinion", "creative", "conversational"]


class StandardClaimExtraction(StrictModel):
    claims: list[StandardAtomicClaim] = Field(max_length=12)


class Generation(StrictModel):
    answer: str = Field(min_length=1, max_length=10000)
    claims: list[AtomicClaim] = Field(max_length=12)


class AnswerGeneration(StrictModel):
    answer: str = Field(min_length=1, max_length=10000)


class ClaimExtraction(StrictModel):
    claims: list[AtomicClaim] = Field(max_length=12)


class NLI(StrictModel):
    entailment: Score
    contradiction: Score
    neutral: Score


class BinaryEntailment(StrictModel):
    evidence_support_score: Score


class Mismatches(StrictModel):
    numeric_mismatch: bool = False
    year_mismatch: bool = False
    date_mismatch: bool = False
    integer_mismatch: bool = False
    decimal_mismatch: bool = False
    percentage_mismatch: bool = False
    currency_mismatch: bool = False
    negation_mismatch: bool = False
    entity_mismatch: bool = False
    unit_mismatch: bool = False


class Evidence(StrictModel):
    source_name: str = Field(max_length=100)
    title: str = Field(max_length=300)
    url: str | None = Field(None, max_length=1000)
    snippet: str = Field(max_length=1200)
    independent: bool = True
    retrieval_score: Score = 0
    ranking_method: Literal["lexical", "embedding"] = "lexical"
    nli: NLI | None = None
    evidence_support_score: Score | None = None
    verification_mode: VerificationMode | None = None
    deterministic_conflict: bool = False
    verifier_error: str | None = None
    passage_classification: Literal["supporting", "conflicting", "ambiguous"] | None = None
    temporal_mismatch: Literal["past_tenure", "different_incumbent", "ambiguous_past_tenure"] | None = None
    mismatches: Mismatches = Field(default_factory=Mismatches)


class Features(Mismatches):
    max_entailment: Score = 0
    max_contradiction: Score = 0
    max_neutral: Score = 0
    top_retrieval_similarity: Score = 0
    mean_retrieval_similarity: Score = 0
    retrieval_confidence: Score = 0
    source_support_count: int = 0
    source_contradiction_count: int = 0
    evidence_count: int = 0


class ShadowDiagnostic(StrictModel):
    enabled: bool = True
    model_status: Literal["ready", "degraded"] = "degraded"
    rule_status: ClaimStatus
    status: ClaimStatus | None = None
    raw_class: ClaimStatus | None = None
    contradiction_score: Score | None = None
    abstained: bool = False
    threshold: float = 0.70
    score_is_calibrated: bool = False
    model_version: str | None = None
    feature_schema_version: str | None = None
    feature_order_sha256: str | None = None
    agree: bool | None = None
    disagreement_type: str | None = None
    reason: str = "Shadow model unavailable"
    error_code: str | None = None
    feature_latency_ms: float = 0
    inference_latency_ms: float = 0
    total_latency_ms: float = 0


class ClaimResult(StrictModel):
    claim_id: str
    text: str
    source_sentence_index: int | None = Field(None, ge=0)
    source_quote: str | None = Field(None, max_length=180)
    contextualized: bool = False
    status: ClaimStatus
    rule_status: ClaimStatus | None = None
    shadow: ShadowDiagnostic | None = None
    risk_score: Score
    score_is_calibrated: bool = False
    verification_method: str = "remote_nli_with_deterministic_checks_v1"
    contradiction_strength: Score = 0
    supporting_evidence_count: int = 0
    contradicting_evidence_count: int = 0
    ambiguous_evidence_count: int = 0
    signals: Features
    decision_reasons: list[str]
    evidence: list[Evidence]


class Telemetry(StrictModel):
    shadow_model_status: Literal["disabled", "ready", "degraded"] = "disabled"
    learned_verifier_status: Literal["disabled", "ready", "degraded"] = "disabled"
    shadow_claims_evaluated: int = 0
    shadow_agreements: int = 0
    shadow_disagreements: int = 0
    shadow_agreement_rate: Score | None = None
    shadow_supported_count: int = 0
    shadow_contradicted_count: int = 0
    shadow_insufficient_count: int = 0
    rule_vs_shadow_conflict_count: int = 0
    shadow_feature_latency_ms: float = 0
    shadow_inference_latency_ms: float = 0
    shadow_total_latency_ms: float = 0
    extraction_mode: ExtractionMode = "standard"
    contextualization_used: bool = False
    retry_count: int = 0
    coverage_warning: bool = False
    grounding_warning: bool = False
    extraction_failure: bool = False
    verification_mode: VerificationMode = "binary_entailment"
    verifier_provider: str = "huggingface"
    verifier_model: str = "facebook/bart-large-mnli"
    verifier_degraded: bool = False
    verifier_status: Literal["not_used", "healthy", "degraded"] = "not_used"
    embedding_provider: Literal["huggingface", "cloudflare"] = "huggingface"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_pooling: str | None = None
    embedding_dimension: int = 384
    embedding_status: Literal["not_used", "healthy", "degraded"] = "not_used"
    retrieval_provider: str = "wikipedia"
    retrieval_status: str = "not_used"
    retrieval_ranking: Literal["not_used", "embedding", "lexical_fallback"] = "not_used"
    ranking_latency_ms: float = 0
    total_latency_ms: float = 0
    generation_latency_ms: float = 0
    coverage_latency_ms: float = 0
    retrieval_latency_ms: float = 0
    embedding_latency_ms: float = 0
    nli_latency_ms: float = 0
    verification_latency_ms: float = 0
    claim_coverage_warning: bool = False
    claim_coverage_ratio: Score = 1
    claim_limit_reached: bool = False
    claim_count: int = 0
    factual_claim_count: int = 0
    nonverifiable_claim_count: int = 0
    contextualized_claim_count: int = 0
    claim_grounding_warning: bool = False
    claim_retry_count: int = 0
    discarded_claim_count: int = 0
    providers: dict[str, str] = Field(
        default_factory=lambda: {
            "groq": "not_used",
            "wikipedia": "not_used",
            "huggingface_embeddings": "not_used",
            "cloudflare_embeddings": "not_used",
            "huggingface_nli": "not_used",
        }
    )
    provider_failures: list[str] = Field(default_factory=list)


class Summary(StrictModel):
    total_verifiable_claims: int
    supported: int
    contradicted: int
    insufficient_evidence: int


class InspectResponse(StrictModel):
    verdict_authority: Literal["rules"] = "rules"
    request_id: str
    prompt: str
    threshold: Score
    primary_response: str
    verdict: Verdict
    risk_score: Score
    score_is_calibrated: bool = False
    risk_score_kind: str = "heuristic_review_priority"
    decision_reasons: list[str]
    claims: list[ClaimResult]
    summary: Summary
    telemetry: Telemetry


class ProviderObservation(StrictModel):
    status: Literal["healthy", "degraded", "unavailable"]
    code: str
    observed_at: str


class HealthResponse(StrictModel):
    status: Literal["configured", "degraded"]
    version: str
    provider_status_kind: Literal["configuration_only_not_live_probe"]
    verification_mode: VerificationMode
    verifier_provider: str
    verifier_model: str
    embedding_provider: Literal["huggingface", "cloudflare"]
    embedding_model: str
    embedding_pooling: str | None
    embedding_dimension: int
    verdict_authority: Literal["rules"]
    shadow_mode: Literal["off", "shadow"]
    shadow_model_status: Literal["disabled", "ready", "degraded"]
    shadow_error_code: str | None
    experimental_local_nli_enabled: bool = False
    experimental_structured_enabled: bool = False
    structured_verification_enabled: bool = False
    embedding_fallback: Literal["lexical", "none"]
    providers: dict[str, Literal["configured", "not_configured"]]
    provider_observations: dict[str, ProviderObservation]
    limits: dict[str, int]
