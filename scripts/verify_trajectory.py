"""Verify one trajectory folder by replaying it and re-rendering every frame.

Checks performed:
  * manifest / rules hash consistency
  * initial state equals the state reconstructed from rules + seed
  * every input row exists for ticks 0..N and tick 0 is empty
  * replaying inputs 1..N reproduces every recorded state exactly (hash + body)
  * every recorded frame exists, matches its file hash and pixels hash, and is
    pixel-identical to a fresh render of the recorded state for that tick
  * trajectory.csv join table agrees with inputs/states (tick, time, frame,
    input text, scores, state hash)
  * result block agrees with the final state and end event
  * two distinct network clients with non-zero input packets are recorded
  * coin-on-wall audit (BUG-001 known defect for the v0.1 rule set)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from acerush import RENDERER_VERSION  # noqa: E402
from acerush.render import render_frame  # noqa: E402
from acerush.rules import keys_to_str, normalise_keys, rules_hash  # noqa: E402
from acerush.sim import CoreRushSim, state_hash  # noqa: E402


def read_jsonl(path: Path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def display_path(path: Path) -> str:
    """Never leak an absolute authoring path into a report when avoidable."""
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except (ValueError, OSError):
        return str(path)


def verify_trajectory(traj_dir: Path, render_checks: bool = True, verbose: bool = False) -> dict:
    started = time.time()
    traj_dir = Path(traj_dir)
    if not traj_dir.is_absolute() and (ROOT / traj_dir).exists():
        traj_dir = ROOT / traj_dir
    reported_path = display_path(traj_dir)
    errors = []
    warnings = []
    checks = {}

    def fail(message):
        errors.append(message)

    manifest_path = traj_dir / "manifest.json"
    if not manifest_path.exists():
        return {
            "path": reported_path, "ok": False, "errors": ["manifest.json missing"],
            "warnings": [], "checks": {}, "elapsed_ms": 0,
        }
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rules = manifest["game"]["rules"]
    seed = int(manifest["game"]["seed"])
    frame_every = int(rules["frame_every_n_ticks"])
    tick_rate = int(rules["tick_rate_hz"])
    version = manifest["game"]["version"]

    if manifest.get("schema") != "clawhunt.playtrajectory/1":
        fail("unexpected schema: %r" % manifest.get("schema"))
    if manifest["game"].get("renderer") != RENDERER_VERSION:
        fail("renderer version mismatch: manifest=%r current=%r" % (
            manifest["game"].get("renderer"), RENDERER_VERSION))
    if manifest["game"].get("git_dirty") is True:
        warnings.append("trajectory was recorded from a dirty working tree")

    checks["rules_hash_matches"] = rules_hash(rules) == manifest["game"]["rules_hash"]
    if not checks["rules_hash_matches"]:
        fail("rules_hash does not match the recorded rules object")

    state_rows = read_jsonl(traj_dir / "states.jsonl")
    input_rows = read_jsonl(traj_dir / "inputs.jsonl")
    frame_rows = read_jsonl(traj_dir / "frames.jsonl")
    event_rows = read_jsonl(traj_dir / "events.jsonl")

    states = {int(row["tick"]): row for row in state_rows}
    inputs = {int(row["tick"]): row for row in input_rows}
    if len(states) != len(state_rows) or len(inputs) != len(input_rows):
        fail("duplicate tick rows in states.jsonl or inputs.jsonl")
    if not states:
        fail("states.jsonl is empty")
        return {
            "path": reported_path, "match_id": manifest.get("match_id"), "version": version,
            "ok": False, "errors": errors, "warnings": warnings, "checks": checks,
            "elapsed_ms": round((time.time() - started) * 1000, 1),
        }

    last_tick = max(states)
    expected_ticks = list(range(0, last_tick + 1))
    checks["state_ticks_contiguous"] = sorted(states) == expected_ticks
    checks["input_ticks_contiguous"] = sorted(inputs) == expected_ticks
    if not checks["state_ticks_contiguous"]:
        fail("state ticks are not contiguous 0..N")
    if not checks["input_ticks_contiguous"]:
        fail("input ticks are not contiguous 0..N")

    sim = CoreRushSim(rules, seed)
    checks["initial_state_matches_rules_seed"] = (
        sim.state == states[0]["state"] and state_hash(sim.state) == states[0]["hash"]
    )
    if not checks["initial_state_matches_rules_seed"]:
        fail("initial state does not match rules + seed")
    tick0_inputs = inputs.get(0, {}).get("inputs", {})
    checks["tick0_inputs_empty"] = all(
        not any(normalise_keys(tick0_inputs.get(str(slot))).values()) for slot in (1, 2)
    )
    if not checks["tick0_inputs_empty"]:
        fail("tick 0 inputs are not empty")

    replay_ok = True
    first_mismatch = None
    for tick in range(1, last_tick + 1):
        row = inputs.get(tick)
        if row is None:
            replay_ok = False
            first_mismatch = first_mismatch or {"tick": tick, "reason": "missing input row"}
            break
        state, _ = sim.step(row["inputs"])
        recorded = states.get(tick)
        if recorded is None:
            replay_ok = False
            first_mismatch = first_mismatch or {"tick": tick, "reason": "missing state row"}
            break
        if state != recorded["state"] or state_hash(state) != recorded["hash"]:
            replay_ok = False
            first_mismatch = {"tick": tick, "reason": "state or hash mismatch"}
            break
    checks["replay_reproduces_every_tick"] = replay_ok
    if not replay_ok:
        fail("replay diverged: %r" % (first_mismatch,))
    replay_ticks = last_tick if replay_ok else (first_mismatch["tick"] - 1 if first_mismatch else 0)

    # -- frames -------------------------------------------------------------
    expected_frame_ticks = list(range(0, last_tick + 1, frame_every))
    indexed = {int(row["tick"]): row for row in frame_rows}
    checks["frame_index_matches_expected_ticks"] = sorted(indexed) == expected_frame_ticks
    if not checks["frame_index_matches_expected_ticks"]:
        fail("frame index ticks do not match ticks 0..N step %d" % frame_every)

    names = {str(p["slot"]): p["name"] for p in manifest.get("players", [])}
    render_meta = {
        "match_id": manifest.get("match_id", ""),
        "version": version,
        "rules": rules,
        "names": names,
    }
    rendered_ok = 0
    render_failures = []
    file_failures = []
    for tick, row in sorted(indexed.items()):
        rel = row["file"]
        frame_path = traj_dir / rel
        if not frame_path.exists():
            file_failures.append({"tick": tick, "reason": "missing file", "file": rel})
            continue
        if sha256_file(frame_path) != row.get("file_sha256"):
            file_failures.append({"tick": tick, "reason": "file sha mismatch", "file": rel})
        with Image.open(frame_path) as img:
            img = img.convert("RGB")
            pixels = hashlib.sha256(img.tobytes()).hexdigest()
            if pixels != row.get("pixels_sha256"):
                file_failures.append({"tick": tick, "reason": "pixels sha mismatch", "file": rel})
            if tick not in states or states[tick]["hash"] != row.get("state_hash"):
                file_failures.append({"tick": tick, "reason": "frame state_hash mismatch", "file": rel})
            if render_checks:
                fresh = render_frame(states[tick]["state"], inputs[tick]["inputs"], render_meta)
                fresh_hash = hashlib.sha256(fresh.convert("RGB").tobytes()).hexdigest()
                if fresh_hash != pixels:
                    render_failures.append({"tick": tick, "expected": fresh_hash, "actual": pixels})
                else:
                    rendered_ok += 1
    checks["frame_files_and_hashes_ok"] = not file_failures
    checks["frames_rerender_pixel_identical"] = not render_failures
    if file_failures:
        fail("frame file/hash failures: %r" % (file_failures[:3],))
    if render_failures:
        fail("frame re-render failures: %r" % (render_failures[:3],))

    # -- CSV join table -----------------------------------------------------
    csv_path = traj_dir / "trajectory.csv"
    csv_failures = []
    if not csv_path.exists():
        fail("trajectory.csv missing")
    else:
        with open(csv_path, "r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if len(rows) != last_tick + 1:
            csv_failures.append({"reason": "row count", "actual": len(rows), "expected": last_tick + 1})
        for row in rows[: last_tick + 1]:
            tick = int(row["tick"])
            if tick not in states or tick not in inputs:
                csv_failures.append({"tick": tick, "reason": "tick missing from jsonl"})
                continue
            if abs(float(row["time_ms"]) - round(tick * 1000.0 / tick_rate, 3)) > 0.001:
                csv_failures.append({"tick": tick, "reason": "time_ms"})
            expected_frame = indexed[tick]["file"] if tick in indexed else ""
            if row["frame_file"] != expected_frame:
                csv_failures.append({"tick": tick, "reason": "frame_file"})
            for slot in ("1", "2"):
                text = inputs[tick]["inputs_text"][slot]
                if row["input_p" + slot] != text:
                    csv_failures.append({"tick": tick, "reason": "input_p" + slot})
                if row["input_p" + slot] != keys_to_str(inputs[tick]["inputs"][slot]):
                    csv_failures.append({"tick": tick, "reason": "input text canonicalisation"})
            for index, slot in enumerate(("1", "2")):
                if int(row["score_p" + slot]) != int(states[tick]["state"]["players"][index]["score"]):
                    csv_failures.append({"tick": tick, "reason": "score_p" + slot})
            if row["state_hash"] != states[tick]["hash"]:
                csv_failures.append({"tick": tick, "reason": "state_hash"})
            if len(csv_failures) > 5:
                break
    checks["csv_join_table_ok"] = not csv_failures
    if csv_failures:
        fail("trajectory.csv failures: %r" % (csv_failures[:3],))

    # -- result, events, counts, files -------------------------------------
    final_state = states[last_tick]["state"]
    result = manifest.get("result", {})
    checks["result_matches_final_state"] = (
        list(result.get("scores", [])) == [p["score"] for p in final_state["players"]]
        and result.get("winner") == final_state["winner"]
        and result.get("ticks") == last_tick
        and result.get("end_reason") == final_state["end_reason"]
        and result.get("final_state_hash") == states[last_tick]["hash"]
    )
    if not checks["result_matches_final_state"]:
        fail("manifest result does not match final state")
    if not final_state.get("finished"):
        fail("trajectory did not finish (state.finished is false)")

    end_events = [e for e in event_rows if e.get("type") == "match_end"]
    checks["match_end_event_consistent"] = len(end_events) == 1 and (
        end_events[0].get("winner") == final_state["winner"]
        and end_events[0].get("score") == [p["score"] for p in final_state["players"]]
    )
    if not checks["match_end_event_consistent"]:
        fail("match_end event missing or inconsistent")

    wall_coin_spawns = [
        e for e in event_rows if e.get("type") == "coin_spawn" and e.get("on_wall")
    ]
    coin_spawns = [e for e in event_rows if e.get("type") == "coin_spawn"]
    coin_rule_fixed = bool(rules.get("coin_spawn_avoids_walls"))
    checks["coin_rule_fixed"] = coin_rule_fixed
    checks["coin_spawn_events"] = len(coin_spawns)
    checks["wall_coin_spawns"] = len(wall_coin_spawns)
    known_defects = []
    if wall_coin_spawns:
        detail = {
            "id": "BUG-001",
            "title": "coin spawned on a wall cell under v0.1.0 rules",
            "count": len(wall_coin_spawns),
            "ticks": [e["tick"] for e in wall_coin_spawns],
            "cells": [e["coin"] for e in wall_coin_spawns],
        }
        if coin_rule_fixed:
            fail("coin spawned on a wall even though coin_spawn_avoids_walls is true")
        else:
            known_defects.append(detail)
            warnings.append("BUG-001 observed under the v0.1.0 rule set (expected for the repro)")

    counts = manifest.get("counts", {})
    actual_counts = {
        "ticks": last_tick,
        "states": len(state_rows),
        "input_rows": len(input_rows),
        "frames": len(frame_rows),
        "events": len(event_rows),
    }
    checks["counts_match"] = all(counts.get(k) == v for k, v in actual_counts.items())
    if not checks["counts_match"]:
        fail("manifest counts do not match files: %r vs %r" % (counts, actual_counts))

    file_hash_failures = []
    for rel, expected in manifest.get("file_hashes", {}).items():
        path = traj_dir / rel
        if not path.exists() or sha256_file(path) != expected:
            file_hash_failures.append(rel)
    checks["file_hashes_ok"] = not file_hash_failures
    if file_hash_failures:
        fail("file hashes do not match manifest: %r" % file_hash_failures)

    network = manifest.get("network", {})
    clients = network.get("clients", [])
    checks["two_distinct_clients"] = (
        len(clients) == 2
        and len({c.get("remote") for c in clients}) == 2
        and all(c.get("input_packets", 0) > 0 for c in clients)
    )
    if not checks["two_distinct_clients"]:
        fail("network evidence does not show two distinct clients with inputs")
    missed_inputs = int(network.get("missed_inputs", counts.get("missed_inputs", 0)))
    checks["no_missed_inputs"] = missed_inputs == 0
    if missed_inputs:
        warnings.append("%d input packets missed their deadline" % missed_inputs)

    report = {
        "path": reported_path,
        "match_id": manifest.get("match_id"),
        "scenario": manifest.get("scenario"),
        "version": version,
        "ticks": last_tick,
        "frames": len(frame_rows),
        "frames_rendered_and_matched": rendered_ok,
        "replay_ticks": replay_ticks,
        "wall_coin_spawns": len(wall_coin_spawns),
        "coin_spawn_events": len(coin_spawns),
        "known_defects": known_defects,
        "result": result,
        "counts": actual_counts,
        "network_clients": [
            {"slot": c.get("slot"), "name": c.get("name"), "remote": c.get("remote"),
             "input_packets": c.get("input_packets")}
            for c in clients
        ],
        "missed_inputs": missed_inputs,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
        "ok": len(errors) == 0,
        "elapsed_ms": round((time.time() - started) * 1000.0, 1),
    }
    if verbose:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify a Core Rush trajectory folder")
    parser.add_argument("trajectory", help="trajectory folder containing manifest.json")
    parser.add_argument("--report", default=None, help="write the JSON report to this path")
    parser.add_argument("--no-render", action="store_true", help="skip re-rendering frames")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    report = verify_trajectory(Path(args.trajectory), render_checks=not args.no_render,
                               verbose=args.verbose)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
