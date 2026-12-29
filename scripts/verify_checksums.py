"""Verify the delivered files against CHECKSUMS.sha256."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checksums", nargs="?", default="CHECKSUMS.sha256")
    args = parser.parse_args(argv)
    manifest = Path(args.checksums)
    base = manifest.resolve().parent
    checked = 0
    failures = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        digest, rel = line.split("  ", 1)
        path = base / rel
        if not path.is_file():
            failures.append({"path": rel, "error": "missing"})
            continue
        actual = sha256_file(path)
        checked += 1
        if actual != digest:
            failures.append({"path": rel, "error": "sha256 mismatch",
                             "expected": digest, "actual": actual})
    result = {"checked": checked, "failures": failures, "ok": len(failures) == 0}
    import json
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
