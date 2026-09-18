"""Input JSONL: {result: <inspection response>, labels: {claim-1: 0|1, ...}}.

1 means human-adjudicated contradiction, 0 means human-adjudicated support.
Omit unresolved claims; never automatically label unknown evidence as false.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.research import FEATURE_NAMES  # noqa: E402
from app.schemas import InspectResponse  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    with (
        open(args.input, encoding="utf-8") as source,
        open(args.output, "w", newline="", encoding="utf-8") as target,
    ):
        writer = csv.DictWriter(target, fieldnames=[*FEATURE_NAMES, "label"])
        writer.writeheader()
        for line in source:
            record = json.loads(line)
            result = InspectResponse.model_validate(record["result"])
            for claim in result.claims:
                label = record["labels"].get(claim.claim_id)
                if label is None:
                    continue
                if type(label) is not int or label not in (0, 1):
                    raise ValueError("Labels must be human-adjudicated binary integers")
                writer.writerow(
                    {**{k: float(v) for k, v in claim.signals.model_dump().items()}, "label": label}
                )


if __name__ == "__main__":
    main()
