from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ClaimExtractionRecord:
    example_id: str
    source: str
    text: str
    target_sentence: str
    gold_claims: tuple[str, ...]


def load_split(path: Path) -> list[ClaimExtractionRecord]:
    records = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                row = json.loads(line)
                context = row["sentence_context"]
                claims = row["claims"]
                if not isinstance(context, list) or not isinstance(claims, list):
                    raise TypeError
                records.append(
                    ClaimExtractionRecord(
                        example_id=f"{path.stem}:{row['sentence_id']}",
                        source=str(row["source"]),
                        # Gold claims were elicited from the designated sentence. The page title
                        # resolves pronouns without introducing unlabeled neighboring facts.
                        text=f"{row['source']}\n{row['sentence']}",
                        target_sentence=str(row["sentence"]),
                        gold_claims=tuple(str(claim) for claim in claims),
                    )
                )
            except (KeyError, TypeError, json.JSONDecodeError) as exc:
                raise ValueError(f"Malformed FEVERFact row {line_number}: {path}") from exc
    return records


def deterministic_sample(
    records: list[ClaimExtractionRecord], limit: int, seed: int
) -> list[ClaimExtractionRecord]:
    selected = list(records)
    random.Random(seed).shuffle(selected)
    return selected[:limit]
