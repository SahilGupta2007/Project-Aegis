from __future__ import annotations

import argparse
import json
from pathlib import Path

from benchmarks.claim_extraction.human_audit import score_audit


def main() -> None:
    parser = argparse.ArgumentParser(description="Score completed human claim-extraction labels")
    parser.add_argument("audit_csv", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = score_audit(args.audit_csv)
    rendered = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
