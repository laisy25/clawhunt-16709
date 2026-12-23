"""Summarise delivered trajectories for the README / playtest review.

Writes one JSON object per trajectory plus totals (no synthetic numbers: every
field is read from the recorded manifest/events and from files on disk).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def summarise(traj_dir: Path) -> dict:
    manifest = json.loads((traj_dir / "manifest.json").read_text(encoding="utf-8"))
    events = []
    with open(traj_dir / "events.jsonl", "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                events.append(json.loads(line))
    counts = Counter(e["type"] for e in events)
    spawns = [e for e in events if e["type"] == "coin_spawn"]
    wall_spawns = [e for e in spawns if e.get("on_wall")]
    hits = [e for e in events if e["type"] == "hit"]
    files = [p for p in traj_dir.rglob("*") if p.is_file()]
    size = sum(p.stat().st_size for p in files)
    return {
        "match_id": manifest["match_id"],
        "scenario": manifest["scenario"],
        "version": manifest["game"]["version"],
        "git_commit": manifest["game"]["git_commit"],
        "git_tag": manifest["game"]["git_tag"],
        "seed": manifest["game"]["seed"],
        "rules_hash": manifest["game"]["rules_hash"],
        "ticks": manifest["result"]["ticks"],
        "nominal_duration_s": round(manifest["result"]["ticks"] / manifest["game"]["tick_rate_hz"], 3),
        "wall_duration_s": round(manifest["result"]["wall_duration_ms"] / 1000.0, 3),
        "frames": manifest["counts"]["frames"],
        "players": [
            {"slot": p["slot"], "name": p["name"], "strategy": p["strategy"]}
            for p in manifest["players"]
        ],
        "winner": manifest["result"]["winner"],
        "scores": manifest["result"]["scores"],
        "end_reason": manifest["result"]["end_reason"],
        "missed_inputs": manifest["counts"]["missed_inputs"],
        "event_counts": dict(sorted(counts.items())),
        "coin_spawns": len(spawns),
        "coin_pickups": counts.get("coin_pickup", 0),
        "hits": len(hits),
        "hit_ticks": [e["tick"] for e in hits],
        "wall_coin_spawns": [
            {"tick": e["tick"], "coin": e["coin"]} for e in wall_spawns
        ],
        "network_clients": [
            {"slot": c["slot"], "name": c["name"], "remote": c["remote"],
             "input_packets": c["input_packets"]}
            for c in manifest["network"]["clients"]
        ],
        "files": len(files),
        "bytes": size,
        "mb": round(size / (1024 * 1024), 2),
        "counts_consistent": (
            manifest["counts"]["events"] == len(events)
            and manifest["counts"]["ticks"] == manifest["result"]["ticks"]
            and manifest["counts"]["frames"] == manifest["result"]["ticks"] // 2 + 1
        ),
    }


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "trajectories"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "evidence" / "summary.json"
    trajectories = [summarise(p.parent) for p in sorted(folder.glob("*/manifest.json"))]
    summary = {
        "schema": "clawhunt.trajectory-summary/1",
        "trajectory_count": len(trajectories),
        "totals": {
            "ticks": sum(t["ticks"] for t in trajectories),
            "frames": sum(t["frames"] for t in trajectories),
            "mb": round(sum(t["bytes"] for t in trajectories) / (1024 * 1024), 2),
            "files": sum(t["files"] for t in trajectories),
        },
        "trajectories": trajectories,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
