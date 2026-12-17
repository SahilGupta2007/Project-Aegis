"""Claim decisions for the primary local ONNX path."""

from app.local_nli_live import QUALIFIER
from app.local_nli_policy import EXPERIMENTAL_POLICY, aggregate
from app.schemas import ClaimResult, Evidence, Features
from app.temporal_roles import explicit_incumbent, present_role, temporal_mismatch, weak_office_reference
from app.text import overlap

REASONS = {
    "incomplete_inference": "Local ONNX inference was incomplete.",
    "conflicting_evidence": "Independent evidence gives both support and contradiction signals.",
    "decisive_contradiction": "Relevant independent evidence meets the frozen local contradiction threshold.",
    "decisive_entailment": "Relevant independent evidence meets the frozen local entailment threshold.",
    "no_decisive_usable_evidence": "No decisive independent evidence meets the local NLI policy.",
    "hedged_or_conditional_source": "A hedge or conditional in the claim or evidence requires review.",
    "past_tenure": "Retrieved evidence places the claimed tenure in the past. Past service cannot support a current officeholder claim.",
    "different_incumbent": "Retrieved evidence names a different current incumbent for the claimed office.",
    "ambiguous_past_tenure": "Retrieved evidence indicates past tenure or status without establishing who holds the role now.",
    "undated_office_reference": "The retrieved title or ordinal does not establish current tenure.",
}


def local_claim_result(index: int, text: str, evidence: list[Evidence]) -> ClaimResult:
    rows, support, contra = [], [], []
    role = present_role(text)
    for item in evidence:
        if role and item.independent and item.source_name == "Wikipedia":
            item.temporal_mismatch = temporal_mismatch(role, item.snippet, item.title)
    decisive_tenure = any(e.temporal_mismatch in {"past_tenure", "different_incumbent"} for e in evidence)
    withheld_support = False
    for item in evidence:
        row = {"snippet": item.snippet, "independent": item.independent, "error": item.verifier_error}
        item.passage_classification = "ambiguous"
        eligible = item.independent and overlap(text, item.snippet) >= EXPERIMENTAL_POLICY.lexical_relevance
        nli = item.nli
        nondecisive_office = bool(
            role
            and role.office_title
            and (
                weak_office_reference(role, item.snippet, item.title)
                or decisive_tenure
                and not explicit_incumbent(role, item.snippet, item.title)
            )
        )
        if item.temporal_mismatch and item.independent:
            item.passage_classification = "conflicting"
            contra.append(item)
        elif eligible and nli and not item.verifier_error:
            if nli.contradiction > max(nli.entailment, nli.neutral):
                item.passage_classification = "conflicting"
                contra.append(item)
            elif nli.entailment >= EXPERIMENTAL_POLICY.entailment:
                if nondecisive_office:
                    withheld_support = True
                else:
                    item.passage_classification = "supporting"
                    support.append(item)
        if nli is not None and not item.temporal_mismatch:
            row["local_nli"] = {
                "entailment_score": 0.0 if nondecisive_office else nli.entailment,
                "contradiction_score": nli.contradiction,
            }
        rows.append(row)
    status, reason = aggregate(text, rows, EXPERIMENTAL_POLICY)
    temporal_reasons = list(dict.fromkeys(e.temporal_mismatch for e in contra if e.temporal_mismatch))
    if reason != "incomplete_inference":
        if support and contra:
            status, reason = "INSUFFICIENT_EVIDENCE", "conflicting_evidence"
        elif temporal_reasons:
            reason = next(
                (signal for signal in temporal_reasons if signal != "ambiguous_past_tenure"),
                temporal_reasons[0],
            )
            status = "INSUFFICIENT_EVIDENCE" if reason == "ambiguous_past_tenure" else "CONTRADICTED"
    clean_support = [item for item in support if not QUALIFIER.search(item.snippet)]
    if status != "INSUFFICIENT_EVIDENCE":
        evidence_hedged = (
            not clean_support
            if status == "SUPPORTED"
            else any(QUALIFIER.search(item.snippet) for item in evidence if item.nli)
        )
        if QUALIFIER.search(text) or evidence_hedged:
            status, reason = "INSUFFICIENT_EVIDENCE", "hedged_or_conditional_source"

    scored = [e for e in evidence if e.nli is not None]
    # Temporal evidence can veto support, but cannot synthesize an NLI score or lower the blocking gate.
    decisive_scores = [
        e.nli.contradiction
        for e in contra
        if e.nli
        and e.nli.contradiction >= EXPERIMENTAL_POLICY.contradiction
        and not e.verifier_error
        and overlap(text, e.snippet) >= EXPERIMENTAL_POLICY.lexical_relevance
    ]
    strength = max(decisive_scores, default=0.0) if status == "CONTRADICTED" else 0.0
    risk = 0.65 if reason == "conflicting_evidence" else 0.5
    if status == "CONTRADICTED":
        risk = max(0.5, strength)
    elif status == "SUPPORTED":
        risk = 1 - max(e.nli.entailment for e in clean_support)
    return ClaimResult(
        claim_id=f"claim-{index + 1}",
        text=text,
        status=status,
        risk_score=risk,
        contradiction_strength=strength,
        verification_method="local_onnx_nli_frozen_policy",
        supporting_evidence_count=len(support),
        contradicting_evidence_count=len(contra),
        ambiguous_evidence_count=len(evidence) - len(support) - len(contra),
        signals=Features(
            max_entailment=max((e.nli.entailment for e in scored), default=0),
            max_contradiction=max((e.nli.contradiction for e in scored), default=0),
            max_neutral=max((e.nli.neutral for e in scored), default=0),
            top_retrieval_similarity=max((e.retrieval_score for e in evidence), default=0),
            mean_retrieval_similarity=sum(e.retrieval_score for e in evidence) / max(1, len(evidence)),
            retrieval_confidence=max((e.retrieval_score for e in scored), default=0),
            source_support_count=len({e.url or e.title for e in support}),
            source_contradiction_count=len({e.url or e.title for e in contra}),
            evidence_count=len(evidence),
        ),
        decision_reasons=[
            REASONS[reason],
            *(REASONS[signal] for signal in temporal_reasons if signal != reason),
            *([REASONS["undated_office_reference"]] if withheld_support else []),
        ],
        evidence=evidence,
    )
