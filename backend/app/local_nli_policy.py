"""Experimental policy selected on SciFact training only. No production decision authority."""

from dataclasses import dataclass

from app.text import overlap


@dataclass(frozen=True)
class Policy:
    entailment: float
    contradiction: float
    lexical_relevance: float


# Frozen before FEVER evaluation; independent of every historical BART/Model A threshold.
EXPERIMENTAL_POLICY = Policy(entailment=0.6, contradiction=0.98, lexical_relevance=0.3)


def aggregate(claim: str, evidence: list[dict], policy: Policy | None) -> tuple[str, str]:
    if any(item.get("error") for item in evidence):
        return "INSUFFICIENT_EVIDENCE", "incomplete_inference"
    support, contradiction = False, False
    for item in evidence:
        signal = item.get("local_nli")
        if not signal or not item.get("independent", True):
            continue
        if policy and overlap(claim, item["snippet"]) < policy.lexical_relevance:
            continue
        if policy:
            support |= signal["entailment_score"] >= policy.entailment
            contradiction |= signal["contradiction_score"] >= policy.contradiction
        else:
            support |= signal["predicted_nli_class"] == "SUPPORTED"
            contradiction |= signal["predicted_nli_class"] == "CONTRADICTED"
    if support and contradiction:
        return "INSUFFICIENT_EVIDENCE", "conflicting_evidence"
    if contradiction:
        return "CONTRADICTED", "decisive_contradiction"
    if support:
        return "SUPPORTED", "decisive_entailment"
    return "INSUFFICIENT_EVIDENCE", "no_decisive_usable_evidence"
