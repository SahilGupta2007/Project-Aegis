"""Explicit download of pinned public artifacts; no hosted inference or credentials."""

from __future__ import annotations

import argparse
from pathlib import Path

import httpx

from app.local_nli import DEFAULT_MODEL_PATH, MANIFEST, sha256, validate_artifacts


def download(destination: Path = DEFAULT_MODEL_PATH) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    base = f"https://huggingface.co/{MANIFEST['model_id']}/resolve/{MANIFEST['revision']}/"
    with httpx.Client(follow_redirects=True, timeout=120) as client:
        for name, spec in MANIFEST["files"].items():
            target = destination / name
            if (
                target.is_file()
                and target.stat().st_size == spec["size"]
                and sha256(target) == spec["sha256"]
            ):
                print(f"Verified cached {name}")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(target.suffix + ".partial")
            # Only this pinned manifest can select downloaded files; no API token is sent.
            with client.stream("GET", base + name) as response:
                response.raise_for_status()
                size = 0
                with temporary.open("wb") as stream:
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > spec["size"]:
                            raise ValueError("Download exceeded pinned size")
                        stream.write(chunk)
            if size != spec["size"] or sha256(temporary) != spec["sha256"]:
                raise ValueError(f"Integrity failure for {name}; partial file retained for diagnosis")
            temporary.replace(target)
            print(f"Downloaded and verified {name}: {size} bytes")
    validate_artifacts(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    download()
