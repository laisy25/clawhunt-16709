"""Create CHECKSUMS.sha256 for the delivered working tree.

The file is a sha256sum-compatible list:

    <sha256>  <relative/posix/path>

Excluded: .git, caches, CHECKSUMS.sha256 itself.  Run from the repository
root (or pass --root); the result covers every present deliverable file.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
EXCLUDE_FILES = {"CHECKSUMS.sha256"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    out = Path(args.out) if args.out else root / "CHECKSUMS.sha256"
    rows = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if path.name in EXCLUDE_FILES:
            continue
        rows.append((sha256_file(path), rel.as_posix()))
    rows.sort(key=lambda item: item[1])
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        for digest, rel in rows:
            fh.write("%s  %s\n" % (digest, rel))
    print(json_dumps({"root": str(root), "out": str(out), "files": len(rows)}))
    return 0


def json_dumps(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)


if __name__ == "__main__":
    sys.exit(main())
