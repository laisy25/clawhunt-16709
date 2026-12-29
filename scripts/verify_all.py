"""Verify every trajectory folder under a root and write one aggregate report."""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from verify_trajectory import verify_trajectory  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def git_state() -> dict:
    """Record the tested commit/tree; evidence-only edits do not count as code dirt."""
    state = {"commit": None, "tree": None, "branch": None,
             "code_dirty_outside_evidence": None}
    try:
        state["commit"] = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True,
            stderr=subprocess.DEVNULL).strip()
        state["tree"] = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD^{tree}"], text=True,
            stderr=subprocess.DEVNULL).strip()
        state["branch"] = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "--abbrev-ref", "HEAD"], text=True,
            stderr=subprocess.DEVNULL).strip()
        output = subprocess.check_output(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
            text=True, stderr=subprocess.DEVNULL)
        dirty = []
        for line in output.splitlines():
            path = line[3:].strip().strip('"')
            if not (path.startswith("evidence/") or path == "CHECKSUMS.sha256"):
                dirty.append(path)
        state["code_dirty_outside_evidence"] = bool(dirty)
        state["dirty_paths_outside_evidence"] = dirty
    except Exception:
        pass
    return state


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify all Core Rush trajectories")
    parser.add_argument("folder", nargs="?", default="data/trajectories")
    parser.add_argument("--report", default="evidence/verification.json")
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    started = time.time()
    folder_display = args.folder
    folder = Path(args.folder)
    scan_root = folder if folder.is_absolute() else (ROOT / folder)
    folders = sorted(p.parent for p in scan_root.glob("*/manifest.json"))
    reports = []
    for traj in folders:
        try:
            display = traj.resolve().relative_to(ROOT)
        except (ValueError, OSError):
            display = traj
        report = verify_trajectory(display, render_checks=not args.no_render,
                                   verbose=False)
        reports.append(report)

    try:
        import PIL
        pillow_version = PIL.__version__
    except Exception:
        pillow_version = None

    aggregate = {
        "schema": "clawhunt.verification/1",
        "generated_utc": utc_now(),
        "tool": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "pillow": pillow_version,
            "verifier": str(Path(__file__).resolve().relative_to(ROOT)),
        },
        "folder": folder_display,
        "git": git_state(),
        "trajectory_count": len(reports),
        "all_ok": all(r["ok"] for r in reports),
        "totals": {
            "ticks": sum(r["ticks"] for r in reports),
            "frames": sum(r["frames"] for r in reports),
            "frames_rendered_and_matched": sum(r.get("frames_rendered_and_matched", 0) for r in reports),
            "replay_ticks": sum(r.get("replay_ticks", 0) for r in reports),
            "coin_spawn_events": sum(r.get("coin_spawn_events", 0) for r in reports),
            "wall_coin_spawns": sum(r.get("wall_coin_spawns", 0) for r in reports),
            "missed_inputs": sum(int(r.get("missed_inputs", 0)) for r in reports),
        },
        "trajectories": reports,
        "elapsed_ms": round((time.time() - started) * 1000.0, 1),
    }
    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = ROOT / report_path
    try:
        report_display = str(report_path.resolve().relative_to(ROOT))
    except ValueError:
        report_display = str(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "schema": aggregate["schema"],
        "report": report_display,
        "git": aggregate["git"],
        "all_ok": aggregate["all_ok"],
        "trajectory_count": aggregate["trajectory_count"],
        "totals": aggregate["totals"],
        "elapsed_ms": aggregate["elapsed_ms"],
        "per_trajectory": [
            {"match_id": r["match_id"], "version": r["version"], "ok": r["ok"],
             "ticks": r["ticks"], "frames": r["frames"],
             "replay_ticks": r.get("replay_ticks"),
             "frames_rendered_and_matched": r.get("frames_rendered_and_matched"),
             "wall_coin_spawns": r.get("wall_coin_spawns"),
             "known_defects": [d["id"] for d in r.get("known_defects", [])],
             "errors": r.get("errors", [])}
            for r in reports
        ],
    }, ensure_ascii=False, separators=(",", ":")))
    return 0 if aggregate["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
