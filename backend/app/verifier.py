from app.schemas import ClaimResult, Evidence, Features, Mismatches, Verdict, VerificationMode
from app.text import overlap

ENTAILMENT_THRESHOLD = 0.8
CONTRADICTION_THRESHOLD = 0.8
LEXICAL_RELEVANCE = 0.35
EMBEDDING_RELEVANCE = 0.55
BINARY_LEXICAL_COVERAGE = 0.7
DETERMINISTIC_CONFLICT_STRENGTH = 0.9  # Rule priority, not a model probability.


def relevant(evidence: Evidence) -> bool:
    minimum = EMBEDDING_RELEVANCE if evidence.ranking_method == "embedding" else LEXICAL_RELEVANCE
    return evidence.retrieval_score >= minimum


def verify_claim(
    index: int, text: str, evidence: list[Evidence], verification_mode: VerificationMode | None = None
) -> ClaimResult:
    usable = [
        e
        for e in evidence
        if e.independent and (e.nli is not None or e.evidence_support_score is not None) and relevant(e)
    ]
    three_way = [e for e in usable if e.nli is not None]
    support = [
        e
        for e in usable
        if (e.nli is not None and e.nli.entailment >= ENTAILMENT_THRESHOLD)
        or (
            e.evidence_support_score is not None
            and e.evidence_support_score >= ENTAILMENT_THRESHOLD
            and overlap(text, e.snippet) >= BINARY_LEXICAL_COVERAGE
            and not any(e.mismatches.model_dump().values())
            and not e.deterministic_conflict
        )
    ]
    contra = [
        e
        for e in usable
        if (e.nli is not None and e.nli.contradiction >= CONTRADICTION_THRESHOLD)
        or (
            e.evidence_support_score is not None
            and e.evidence_support_score < ENTAILMENT_THRESHOLD
            and e.deterministic_conflict
        )
    ]
    for item in evidence:
        item.passage_classification = (
            "supporting" if item in support else "conflicting" if item in contra else "ambiguous"
        )
    flags = {key: any(getattr(e.mismatches, key) for e in usable) for key in Mismatches.model_fields}
    features = Features(
        **flags,
        max_entailment=max((e.nli.entailment for e in three_way), default=0),
        max_contradiction=max((e.nli.contradiction for e in three_way), default=0),
        max_neutral=max((e.nli.neutral for e in three_way), default=0),
        top_retrieval_similarity=max((e.retrieval_score for e in evidence), default=0),
        mean_retrieval_similarity=sum(e.retrieval_score for e in evidence) / max(1, len(evidence)),
        retrieval_confidence=max((e.retrieval_score for e in usable), default=0),
        source_support_count=len({e.url or e.title for e in support}),
        source_contradiction_count=len({e.url or e.title for e in contra}),
        evidence_count=len(evidence),
    )
    status = "INSUFFICIENT_EVIDENCE"
    risk = 0.5  # Review priority, not the probability that an unsupported claim is false.
    reasons: list[str] = []
    contradiction_strength = max(
        (e.nli.contradiction if e.nli is not None else DETERMINISTIC_CONFLICT_STRENGTH for e in contra),
        default=0,
    )
    if support and contra:
        reasons.append("Relevant evidence gives competing support and contradiction signals")
        risk = 0.65
    elif contra:
        status, risk = "CONTRADICTED", contradiction_strength
        reasons.append(
            "Relevant evidence has a high three-way NLI contradiction score or an aligned deterministic conflict"
        )
        reasons.append(
            f"{features.source_contradiction_count} distinct source page(s) give contradiction signals"
        )
    elif support and not any(flags.values()) and not any(e.verifier_error for e in evidence):
        status = "SUPPORTED"
        risk = 1 - max(e.nli.entailment if e.nli is not None else e.evidence_support_score for e in support)
        reasons.append("Relevant retrieved evidence has high support (>= 0.80), without mismatch flags")
    elif support:
        reasons.append("Support requires review because mismatch checks or verifier failures remain")
    else:
        reasons.append(
            "No decisive support or explicit conflict; low binary support does not prove contradiction"
        )
    if not evidence:
        reasons.append("No evidence was retrieved; absence of evidence does not establish falsehood")
    if evidence and not any(e.independent for e in evidence):
        reasons.append("User-provided context is not independent corroboration")
    reasons.extend(f"Heuristic {key.replace('_', ' ')} detected" for key, value in flags.items() if value)
    return ClaimResult(
        claim_id=f"claim-{index + 1}",
        text=text,
        status=status,
        risk_score=risk,
        contradiction_strength=contradiction_strength,
        verification_method=(
            "remote_binary_entailment_with_deterministic_checks_v1"
            if verification_mode == "binary_entailment"
            or any(e.verification_mode == "binary_entailment" for e in evidence)
            else "remote_nli_with_deterministic_checks_v1"
        ),
        supporting_evidence_count=len(support),
        contradicting_evidence_count=len(contra),
        ambiguous_evidence_count=len(evidence) - len(support) - len(contra),
        signals=features,
        decision_reasons=reasons,
        evidence=evidence,
    )


def response_verdict(
    claims: list[ClaimResult], threshold: float, coverage_warning: bool, failures: list[str]
) -> tuple[Verdict, list[str]]:
    if coverage_warning:
        return "REVIEW", ["Claim extraction may be incomplete or insufficiently grounded"]
    if any(
        c.status == "CONTRADICTED" and c.contradiction_strength > 0 and c.contradiction_strength >= threshold
        for c in claims
    ):
        return "BLOCK", [
            "At least one factual claim has decisive contradiction evidence above your threshold"
        ]
    if failures:
        return "REVIEW", ["One or more evidence or verification providers failed"]
    if not claims:
        return "PASS", [
            "No verifiable factual claims detected; this is not a factual correctness certification"
        ]
    if any(c.status != "SUPPORTED" for c in claims):
        return "REVIEW", ["Some claims remain unsupported, ambiguous, or below the blocking threshold"]
    return "PASS", ["All extracted factual claims are supported by available independent evidence"]
