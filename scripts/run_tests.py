"""Run the full test suite and write evidence/test-unit.log with version info.

The log records the commit/tree that was actually tested, the dirty state of
code/data files (evidence files are excluded from that check), the Python and
Pillow versions, the command, output and exit status.  Committing the resulting
log later does not change the tested code/data tree.
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / "evidence" / "test-unit.log"
EVIDENCE_PREFIXES = ("evidence/", "CHECKSUMS.sha256")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def git_output(args):
    try:
        return subprocess.check_output(
            ["git", "-C", str(ROOT)] + args, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return None


def code_dirty():
    try:
        output = subprocess.check_output(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
            text=True, stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None
    paths = []
    for line in output.splitlines():
        path = line[3:].strip().strip('"')
        if not path.startswith(EVIDENCE_PREFIXES):
            paths.append(path)
    return paths


def pillow_version():
    try:
        import PIL
        return PIL.__version__
    except Exception:
        return None


def main() -> int:
    started = time.time()
    commit = git_output(["rev-parse", "HEAD"])
    tree = git_output(["rev-parse", "HEAD^{tree}"])
    branch = git_output(["rev-parse", "--abbrev-ref", "HEAD"])
    dirty_paths = code_dirty()
    header = [
        "# Core Rush test record",
        "# tested_commit: %s" % commit,
        "# tested_tree: %s" % tree,
        "# branch: %s" % branch,
        "# code_dirty_outside_evidence: %s" % (None if dirty_paths is None else bool(dirty_paths)),
        "# dirty_paths_outside_evidence: %s" % (None if dirty_paths is None else json.dumps(dirty_paths, ensure_ascii=False)),
        "# python: %s" % sys.version.split()[0],
        "# pillow: %s" % pillow_version(),
        "# platform: %s" % platform.platform(),
        "# e2e_temp_override: %s" % (os.environ.get("CORE_RUSH_E2E_TMP") or "unset"),
        "# started_utc: %s" % utc_now(),
        "# command: %s -m unittest discover -s tests -v" % sys.executable,
        "# note: a later commit that only adds evidence logs (evidence/, CHECKSUMS.sha256)",
        "#       does not change the tested code/data tree; see docs/DELIVERY.md section 8.",
        "",
    ]
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        command, cwd=str(ROOT), env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, errors="replace",
    )
    elapsed = time.time() - started
    footer = [
        "",
        "# finished_utc: %s" % utc_now(),
        "# duration_seconds: %.3f" % elapsed,
        "# returncode: %s" % completed.returncode,
        "# result: %s" % ("PASS" if completed.returncode == 0 else "FAIL"),
        "",
    ]
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text("\n".join(header) + (completed.stdout or "") + "\n".join(footer),
                        encoding="utf-8", newline="\n")
    sys.stdout.write(completed.stdout or "")
    sys.stdout.write("\n".join(footer))
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
