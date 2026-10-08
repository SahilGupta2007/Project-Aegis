"""Official FEVER 2018 development claims and released Wikipedia sentence references."""

from __future__ import annotations

import json
import random
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

LABELS = {
    "SUPPORTS": "SUPPORTED",
    "REFUTES": "CONTRADICTED",
    "NOT ENOUGH INFO": "INSUFFICIENT_EVIDENCE",
}
CLAIMS_URL = "https://fever.ai/download/fever/shared_task_dev.jsonl"
WIKI_URL = "https://fever.ai/download/fever/wiki-pages.zip"
CLAIMS_MD5 = "4eecc1018b3d2bd46089ca36d886f439"
WIKI_MD5 = "ed8bfd894a2c47045dca61f0c8dc4c07"


@dataclass(frozen=True)
class FeverRecord:
    example_id: str
    claim: str
    label: str
    # One complete released evidence set, chosen by shortest set then source order.
    evidence: tuple[tuple[str, int], ...]
    evidence_set_count: int


def parse_record(row: dict) -> FeverRecord:
    label = row["label"]
    if label not in LABELS:
        raise ValueError(f"Unknown FEVER label {label!r}")
    if not isinstance(row.get("claim"), str) or not isinstance(row.get("evidence"), list):
        raise ValueError(f"Invalid FEVER claim/evidence schema for {row.get('id')}")
    sets = []
    for group in row["evidence"]:
        if not isinstance(group, list) or not group:
            raise ValueError(f"Invalid FEVER evidence group for {row['id']}")
        refs = []
        for item in group:
            if not isinstance(item, list) or len(item) != 4:
                raise ValueError(f"Invalid FEVER evidence tuple for {row['id']}")
            page, sentence = item[2:]
            if page is None and sentence is None:
                continue
            if not isinstance(page, str) or not isinstance(sentence, int) or sentence < 0:
                raise ValueError(f"Invalid FEVER page/sentence pointer for {row['id']}")
            refs.append((page, sentence))
        if refs:
            sets.append(tuple(dict.fromkeys(refs)))
    if label != "NOT ENOUGH INFO" and not sets:
        raise ValueError(f"Missing gold evidence for {row['id']}")
    if label == "NOT ENOUGH INFO" and sets:
        raise ValueError(f"NEI has unexpected gold evidence for {row['id']}")
    chosen = min(sets, key=len) if sets else ()
    return FeverRecord(str(row["id"]), row["claim"], label, chosen, len(sets))


def load_claims(path: Path) -> list[FeverRecord]:
    with path.open(encoding="utf-8") as handle:
        return [parse_record(json.loads(line)) for line in handle if line.strip()]


def sample(records: list[FeverRecord], per_class: int = 100, seed: int = 42) -> list[FeverRecord]:
    rng = random.Random(seed)
    groups = {label: [row for row in records if row.label == label] for label in LABELS}
    if any(len(group) < per_class for group in groups.values()):
        raise ValueError("Too few FEVER development examples for balanced sample")
    selected = [row for group in groups.values() for row in rng.sample(group, per_class)]
    rng.shuffle(selected)
    return selected


def counts(records: list[FeverRecord]) -> dict[str, int]:
    found = Counter(row.label for row in records)
    return {label: found[label] for label in LABELS}


def resolve_evidence(archive: Path, records: list[FeverRecord]) -> dict[tuple[str, int], str]:
    """Stream the official archive once; keep only cited sentences, not the 1.7 GB corpus."""
    needed = {ref for record in records for ref in record.evidence}
    pages = {page for page, _ in needed}
    canonical_pages = {unicodedata.normalize("NFC", page): page for page in pages}
    encoded_pages = {
        json.dumps(unicodedata.normalize(form, page))[1:-1].encode("ascii")
        for page in pages
        for form in ("NFC", "NFD")
    }
    found: dict[tuple[str, int], str] = {}
    with zipfile.ZipFile(archive) as wiki:
        for member in wiki.infolist():
            if not member.filename.startswith("wiki-pages/wiki-") or not member.filename.endswith(".jsonl"):
                continue
            with wiki.open(member) as handle:
                for raw in handle:
                    # Official JSONL puts id first. Check its serialized bytes before parsing
                    # millions of unrelated articles; parse matching rows in full below.
                    if raw.startswith(b'{"id": "'):
                        end = raw.find(b'", "text":', 8)
                        if end >= 0 and raw[8:end] not in encoded_pages:
                            continue
                    row = json.loads(raw)
                    page = canonical_pages.get(unicodedata.normalize("NFC", str(row.get("id"))))
                    if page is None:
                        continue
                    for line in str(row["lines"]).splitlines():
                        parts = line.split("\t", 2)
                        if len(parts) < 2:
                            continue
                        try:
                            key = (page, int(parts[0]))
                        except ValueError:
                            continue
                        if key in needed:
                            found[key] = parts[1]
            if len(found) == len(needed):
                break
    missing = needed - found.keys()
    if missing:
        raise ValueError(f"Missing {len(missing)} cited FEVER sentences; first: {sorted(missing)[:5]}")
    return found
