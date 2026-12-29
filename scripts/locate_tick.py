"""Show everything recorded for one tick of a trajectory.

Usage:
  python scripts/locate_tick.py <trajectory_dir> <tick>

Prints the frame, applied input, state, events and CSV row for that tick, plus
the provenance fields (version / commit / tag) needed to locate a review item.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path


def read_jsonl(path: Path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trajectory")
    parser.add_argument("tick", type=int)
    args = parser.parse_args(argv)

    traj = Path(args.trajectory)
    if not traj.is_absolute():
        candidate = Path.cwd() / traj
        if candidate.exists():
            traj = candidate
    manifest = json.loads((traj / "manifest.json").read_text(encoding="utf-8"))
    tick = int(args.tick)
    inputs = {int(r["tick"]): r for r in read_jsonl(traj / "inputs.jsonl")}
    states = {int(r["tick"]): r for r in read_jsonl(traj / "states.jsonl")}
    frames = {int(r["tick"]): r for r in read_jsonl(traj / "frames.jsonl")}
    events = [r for r in read_jsonl(traj / "events.jsonl") if int(r.get("tick", -1)) == tick]
    csv_row = None
    with open(traj / "trajectory.csv", "r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if int(row["tick"]) == tick:
                csv_row = row
                break
    if tick not in states or tick not in inputs:
        print(json.dumps({"error": "tick not found", "tick": tick, "trajectory": str(traj)},
                         ensure_ascii=False, indent=2))
        return 2

    frame = frames.get(tick)
    frame_path = None
    if frame:
        frame_path = str((traj / frame["file"]).resolve())
    output = {
        "trajectory": str(traj),
        "match_id": manifest.get("match_id"),
        "scenario": manifest.get("scenario"),
        "version": manifest.get("game", {}).get("version"),
        "git_commit": manifest.get("game", {}).get("git_commit"),
        "git_tag": manifest.get("game", {}).get("git_tag"),
        "rules_hash": manifest.get("game", {}).get("rules_hash"),
        "tick": tick,
        "frame": frame,
        "frame_path": frame_path,
        "frame_exists": bool(frame_path and Path(frame_path).exists()),
        "inputs": inputs[tick],
        "state_record": states[tick],
        "events": events,
        "csv_row": csv_row,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
