from __future__ import annotations

import json
import tarfile
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

SOURCE_URL = "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz"
SOURCE_REPOSITORY = "https://github.com/allenai/scifact"
REVISION = "release/latest (archive last-modified 2021-01-26)"
LICENSE = "Claims/evidence: CC BY 4.0; abstracts: ODC-By 1.0; code: Apache-2.0"
LABELS = {"SUPPORT": "SUPPORTED", "CONTRADICT": "CONTRADICTED", "NOINFO": "INSUFFICIENT_EVIDENCE"}


@dataclass(frozen=True)
class SciFactRecord:
    example_id: str
    claim: str
    label: str
    documents: tuple[dict[str, Any], ...]
    rationale_sentences: tuple[str, ...]


def _read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Malformed JSONL at {path}:{line_number}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"Expected object at {path}:{line_number}")
            yield value


def download(root: Path) -> Path:
    data = root / "data"
    if (data / "corpus.jsonl").is_file() and (data / "claims_dev.jsonl").is_file():
        return data
    root.mkdir(parents=True, exist_ok=True)
    archive = root / "scifact-data.tar.gz"
    if not archive.is_file():
        urllib.request.urlretrieve(SOURCE_URL, archive)  # noqa: S310 - fixed HTTPS dataset URL
    with tarfile.open(archive, "r:gz") as bundle:
        members = [
            m for m in bundle.getmembers() if m.name.startswith("data/") and ".." not in Path(m.name).parts
        ]
        bundle.extractall(root, members=members, filter="data")
    return data


def map_label(raw: str) -> str:
    try:
        return LABELS[raw]
    except KeyError as exc:
        raise ValueError(f"Unknown SciFact label: {raw!r}") from exc


def load(data: Path, split: str = "dev") -> list[SciFactRecord]:
    if split not in {"train", "dev"}:
        raise ValueError("SciFact benchmark requires a labeled train or dev split")
    corpus = {int(row["doc_id"]): row for row in _read_jsonl(data / "corpus.jsonl")}
    records: list[SciFactRecord] = []
    for row in _read_jsonl(data / f"claims_{split}.jsonl"):
        evidence = row.get("evidence")
        if not isinstance(evidence, dict) or not isinstance(row.get("cited_doc_ids"), list):
            raise ValueError(f"Malformed SciFact claim record: {row.get('id', '<missing>')}")
        raw_labels = {
            rationale["label"]
            for rationales in evidence.values()
            for rationale in rationales
            if isinstance(rationale, dict) and "label" in rationale
        }
        if len(raw_labels) > 1:
            raise ValueError(f"Conflicting labels for SciFact claim {row['id']}")
        raw_label = next(iter(raw_labels), "NOINFO")
        map_label(raw_label)  # Reject schema drift before constructing model inputs.
        doc_ids = list(dict.fromkeys([*map(int, row["cited_doc_ids"]), *map(int, evidence)]))
        try:
            documents = tuple(corpus[doc_id] for doc_id in doc_ids)
        except KeyError as exc:
            raise ValueError(f"Missing corpus document {exc.args[0]} for claim {row['id']}") from exc
        rationales: list[str] = []
        for doc_id, groups in evidence.items():
            abstract = corpus[int(doc_id)]["abstract"]
            for group in groups:
                for sentence_id in group.get("sentences", []):
                    try:
                        rationales.append(abstract[int(sentence_id)])
                    except (IndexError, TypeError, ValueError) as exc:
                        raise ValueError(f"Bad rationale index for claim {row['id']}") from exc
        records.append(
            SciFactRecord(
                example_id=str(row["id"]),
                claim=str(row["claim"]),
                label=raw_label,
                documents=documents,
                rationale_sentences=tuple(dict.fromkeys(rationales)),
            )
        )
    return records


def class_counts(records: Iterable[SciFactRecord]) -> dict[str, int]:
    counts = Counter(record.label for record in records)
    return {label: counts[label] for label in LABELS}


def stratified_sample(
    records: list[SciFactRecord], limit: int, seed: int, classes: tuple[str, ...]
) -> list[SciFactRecord]:
    import random

    unknown = set(classes) - LABELS.keys()
    if unknown:
        raise ValueError(f"Unknown classes: {sorted(unknown)}")
    rng = random.Random(seed)
    groups = {label: [r for r in records if r.label == label] for label in classes}
    for group in groups.values():
        rng.shuffle(group)
    eligible = [record for label in classes for record in groups[label]]
    if limit >= len(eligible):
        rng.shuffle(eligible)
        return eligible
    base, remainder = divmod(limit, len(classes))
    sampled = [
        record for i, label in enumerate(classes) for record in groups[label][: base + (i < remainder)]
    ]
    rng.shuffle(sampled)
    return sampled
