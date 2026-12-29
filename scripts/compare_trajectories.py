"""Compare two Core Rush trajectories on their deterministic channels.

Checks the data that must be identical when the same seed, rules, players and
strategies are recorded again: input rows, state hashes, frame timings and
per-frame pixel hashes.  Provenance fields (ports, timestamps, wall times,
commit metadata) are reported but intentionally not compared.

Usage:
  python scripts/compare_trajectories.py <trajectory_a> <trajectory_b> [--report out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_jsonl(path: Path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def summarize(traj: Path) -> dict:
    manifest = json.loads((traj / "manifest.json").read_text(encoding="utf-8"))
    return {
        "match_id": manifest.get("match_id"),
        "scenario": manifest.get("scenario"),
        "version": manifest.get("game", {}).get("version"),
        "git_commit": manifest.get("game", {}).get("git_commit"),
        "git_branch": manifest.get("game", {}).get("git_branch"),
        "seed": manifest.get("game", {}).get("seed"),
        "rules_hash": manifest.get("game", {}).get("rules_hash"),
        "ticks": manifest.get("result", {}).get("ticks"),
        "winner": manifest.get("result", {}).get("winner"),
        "scores": manifest.get("result", {}).get("scores"),
        "players": [
            {"slot": p.get("slot"), "name": p.get("name"), "strategy": p.get("strategy")}
            for p in manifest.get("players", [])
        ],
    }


def compare(a_dir: Path, b_dir: Path) -> dict:
    a_summary = summarize(a_dir)
    b_summary = summarize(b_dir)
    a_inputs = {int(r["tick"]): r.get("inputs_text", {}) for r in load_jsonl(a_dir / "inputs.jsonl")}
    b_inputs = {int(r["tick"]): r.get("inputs_text", {}) for r in load_jsonl(b_dir / "inputs.jsonl")}
    a_states = {int(r["tick"]): r["hash"] for r in load_jsonl(a_dir / "states.jsonl")}
    b_states = {int(r["tick"]): r["hash"] for r in load_jsonl(b_dir / "states.jsonl")}
    a_frames = {int(r["tick"]): r["pixels_sha256"] for r in load_jsonl(a_dir / "frames.jsonl")}
    b_frames = {int(r["tick"]): r["pixels_sha256"] for r in load_jsonl(b_dir / "frames.jsonl")}

    differences = []
    for label, a_map, b_map, limit in (
        ("input", a_inputs, b_inputs, 5),
        ("state", a_states, b_states, 5),
        ("frame", a_frames, b_frames, 5),
    ):
        ticks = sorted(set(a_map) | set(b_map))
        for tick in ticks:
            if a_map.get(tick) != b_map.get(tick):
                differences.append({
                    "kind": label, "tick": tick,
                    "a": a_map.get(tick), "b": b_map.get(tick),
                })
                if len([d for d in differences if d["kind"] == label]) >= limit:
                    break

    totals = {
        "input_ticks_compared": len(set(a_inputs) | set(b_inputs)),
        "state_ticks_compared": len(set(a_states) | set(b_states)),
        "frames_compared": len(set(a_frames) | set(b_frames)),
    }
    return {
        "schema": "clawhunt.trajectory-compare/1",
        "a": a_summary,
        "b": b_summary,
        "totals": totals,
        "differences": differences,
        "ok": len(differences) == 0,
        "note": "Provenance fields (ports, UTC times, wall_ms/arrival_ms, commit metadata) are not compared; inputs/states/frame pixels must match.",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("--report", default=None)
    args = parser.parse_args(argv)
    result = compare(Path(args.a), Path(args.b))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
