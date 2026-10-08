from __future__ import annotations

import re
import statistics
import unicodedata

from app.text import looks_factual, sentences
from benchmarks.claim_extraction.matcher import similarity


def duplicate_indices(claims: list[str]) -> list[int]:
    duplicates = set()
    for right in range(len(claims)):
        if any(
            (scores := similarity(claims[left], claims[right]))["score"] >= 0.88 or scores["token_f1"] >= 0.95
            for left in range(right)
        ):
            duplicates.add(right)
    return sorted(duplicates)


def suspicious_extraction(source: str, claims: list[dict]) -> list[str]:
    warnings = []
    factual_sentences = [sentence for sentence in sentences(source) if looks_factual(sentence)]
    if len(claims) > max(4, len(factual_sentences) * 4):
        warnings.append("claim_count_much_larger_than_factual_sentence_count")
    source_numbers = set(re.findall(r"\b\d+(?:[.,]\d+)*\b", source))
    folded_source = "".join(
        character
        for character in unicodedata.normalize("NFKD", source.casefold())
        if not unicodedata.combining(character)
    )
    for index, claim in enumerate(claims):
        text = claim["text"]
        extra_numbers = set(re.findall(r"\b\d+(?:[.,]\d+)*\b", text)) - source_numbers
        entities = re.findall(r"(?<![.!?]\s)\b[A-Z][\w.-]*(?:\s+[A-Z][\w.-]*)*", text)
        extra_entities = []
        for entity in entities:
            folded = "".join(
                character
                for character in unicodedata.normalize("NFKD", entity.strip(".-").casefold())
                if not unicodedata.combining(character)
            )
            if folded not in folded_source:
                extra_entities.append(entity)
        if extra_numbers:
            warnings.append(f"claim_{index}:unsupported_number_or_date")
        if extra_entities:
            warnings.append(f"claim_{index}:unsupported_named_entity")
        if similarity(source, text)["token_f1"] < 0.20:
            warnings.append(f"claim_{index}:very_low_source_token_overlap")
    return sorted(set(warnings))


def summarize(rows: list[dict]) -> dict:
    usable = [row for row in rows if not row.get("provider_error")]
    gold_count = sum(row["gold_claim_count"] for row in usable)
    predicted_count = sum(row["predicted_claim_count"] for row in usable)
    matched = sum(len(row["matching"]["matches"]) for row in usable)
    duplicate_count = sum(len(row["duplicate_indices"]) for row in usable)
    precision = matched / predicted_count if predicted_count else (0.0 if usable else None)
    recall = matched / gold_count if gold_count else (0.0 if usable else None)
    absolute_errors = [abs(row["predicted_claim_count"] - row["gold_claim_count"]) for row in usable]
    return {
        "examples_requested": len(rows),
        "examples_completed": len(usable),
        "provider_failure_count": len(rows) - len(usable),
        "gold_claim_count": gold_count,
        "predicted_claim_count": predicted_count,
        "claim_count_absolute_error_total": sum(absolute_errors),
        "claim_count_mae": statistics.fmean(absolute_errors) if absolute_errors else None,
        "claim_count_ratio": predicted_count / gold_count if gold_count else None,
        "matched_gold_claims": matched,
        "unmatched_gold_claims": gold_count - matched,
        "unmatched_predicted_claims": predicted_count - matched,
        "claim_precision": precision,
        "claim_recall": recall,
        "claim_f1": (
            2 * precision * recall / (precision + recall)
            if precision is not None and recall is not None and precision + recall
            else (0.0 if usable else None)
        ),
        "duplicate_count": duplicate_count,
        "duplicate_rate": duplicate_count / predicted_count if predicted_count else 0.0,
        "zero_claim_rate": sum(row["predicted_claim_count"] == 0 for row in usable) / len(usable)
        if usable
        else None,
        "over_extraction_rate": sum(row["predicted_claim_count"] > row["gold_claim_count"] for row in usable)
        / len(usable)
        if usable
        else None,
        "under_extraction_rate": sum(row["predicted_claim_count"] < row["gold_claim_count"] for row in usable)
        / len(usable)
        if usable
        else None,
        "retry_rate": sum(row.get("retry_count", 0) > 0 for row in usable) / len(usable) if usable else None,
        "structured_output_failure_rate": sum(row.get("structured_output_failures", 0) > 0 for row in usable)
        / len(usable)
        if usable
        else None,
        "grounding_warning_rate": sum(row.get("grounding_warning", False) for row in usable) / len(usable)
        if usable
        else None,
        "extraction_failure_rate": sum(row.get("extraction_failed", False) for row in usable) / len(usable)
        if usable
        else None,
        "discarded_claim_count": sum(row.get("discarded_claim_count", 0) for row in usable),
        "discarded_claim_rate": (
            sum(row.get("discarded_claim_count", 0) for row in usable)
            / (predicted_count + sum(row.get("discarded_claim_count", 0) for row in usable))
            if predicted_count + sum(row.get("discarded_claim_count", 0) for row in usable)
            else 0.0
        ),
        "first_pass_success_rate": sum(row.get("first_pass_success", False) for row in usable) / len(usable)
        if usable
        else None,
        "retry_success_rate": sum(row.get("retry_success", False) for row in usable) / len(usable)
        if usable
        else None,
        "provenance_failure_count": sum(row.get("provenance_failure_count", 0) for row in usable),
        "provenance_repair_count": sum(row.get("provenance_repair_count", 0) for row in usable),
        "ungrounded_claim_count": sum(row.get("ungrounded_claim_count", 0) for row in usable),
        "contextualized_claim_count": sum(row.get("contextualized_claim_count", 0) for row in usable),
        "suspicious_extraction_rate": sum(bool(row["suspicious_warnings"]) for row in usable) / len(usable)
        if usable
        else None,
        "matching_disclaimer": (
            "Approximate lexical one-to-one matching; it is not semantic equivalence or human judgment."
        ),
        "metric_definitions": {
            "over_extraction_rate": "fraction of examples where predicted count > gold count",
            "under_extraction_rate": "fraction of examples where predicted count < gold count",
            "duplicate_rate": "later near-duplicate predicted claims / all predicted claims",
            "zero_claim_rate": "fraction of examples with no predicted factual claims",
            "retry_rate": "fraction of completed examples requiring the single allowed retry",
            "structured_output_failure_rate": (
                "fraction of completed examples whose first structured response failed validation"
            ),
            "grounding_warning_rate": "fraction of completed examples flagged by the fidelity guard",
            "extraction_failure_rate": "fraction degraded to no claims after one failed retry",
        },
    }
