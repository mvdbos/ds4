#!/usr/bin/env python3
"""Verify archived result identities without running a model or server."""
import hashlib
import json
from pathlib import Path


def main():
    base = Path(__file__).resolve().parent
    manifest = json.loads((base / "archive-manifest.json").read_text())
    total = 0
    for record in manifest["files"]:
        path = (base / record["path"]).resolve()
        if not path.is_relative_to(base) or path.is_symlink():
            raise ValueError(f"Invalid archive path: {record['path']}")
        data = path.read_bytes()
        if len(data) != record["bytes"]:
            raise ValueError(f"Size mismatch: {record['path']}")
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {record['path']}")
        if path.suffix == ".json":
            json.loads(data)
        total += len(data)
    expected = manifest["summary"]
    if len(manifest["files"]) != expected["files"] or total != expected["bytes"]:
        raise ValueError("Manifest totals differ")
    print(f"Verified {len(manifest['files'])} archived files ({total:,} bytes).")


if __name__ == "__main__":
    main()
