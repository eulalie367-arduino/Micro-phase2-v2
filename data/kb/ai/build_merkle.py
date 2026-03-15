#!/usr/bin/env python3
"""
Builds a Merkle hierarchy over data/kb/ai/.
Each leaf file gets a SHA-256 content hash.
Each directory gets a manifest.json: {filename: hash, ...} + self hash.
Root manifest.json covers all categories.
Run from project root: python3 data/kb/ai/build_merkle.py
"""

import hashlib
import json
from pathlib import Path

KB_ROOT = Path(__file__).parent
IGNORE = {"build_merkle.py", "manifest.json"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_dir_manifest(directory: Path) -> str:
    """Recursively build manifests. Returns this directory's hash."""
    entries = {}

    for child in sorted(directory.iterdir()):
        if child.name in IGNORE:
            continue
        if child.is_file() and child.suffix == ".md":
            content = child.read_bytes()
            entries[child.name] = sha256(content)
        elif child.is_dir():
            child_hash = build_dir_manifest(child)
            entries[child.name] = child_hash

    manifest = {"entries": entries, "hash": None}
    # Directory hash = SHA-256 of sorted "name:hash\n" pairs
    blob = "\n".join(f"{k}:{v}" for k, v in sorted(entries.items())).encode()
    dir_hash = sha256(blob)
    manifest["hash"] = dir_hash

    manifest_path = directory / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return dir_hash


if __name__ == "__main__":
    root_hash = build_dir_manifest(KB_ROOT)
    print(f"Merkle root: {root_hash}")
    print(f"Manifests written under {KB_ROOT}")
