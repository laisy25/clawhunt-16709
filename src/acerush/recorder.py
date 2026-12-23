"""Trajectory writer: one folder per match with a strict, verifiable layout.

Layout (relative to the trajectory folder)::

    manifest.json      provenance, rules, counts, alignment contract
    inputs.jsonl       one row per tick: exactly the input object applied
    states.jsonl       one row per tick: full state + canonical state hash
    events.jsonl       game events and network events, tick stamped
    frames.jsonl       one row per captured frame (tick -> PNG, hashes)
    trajectory.csv     join table: tick -> time, frame, inputs, scores, hash
    frames/            frame_00000.png ... (every frame_every_n_ticks)

Tick 0 is the initial state and has an empty input row.  Tick t >= 1 is the
state produced by applying inputs[t].
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from . import RENDERER_VERSION, SCHEMA
from .rules import keys_to_str, normalise_keys, normalise_rules, rules_hash
from .sim import state_hash


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def git_info() -> dict:
    root = project_root()
    info = {"commit": None, "dirty": None, "tag": None, "branch": None}
    try:
        info["commit"] = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True,
            stderr=subprocess.DEVNULL, timeout=10,
        ).strip()
        status = subprocess.check_output(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
            text=True, stderr=subprocess.DEVNULL, timeout=10,
        )
        info["dirty"] = bool(status.strip())
        info["branch"] = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "--abbrev-ref", "HEAD"], text=True,
            stderr=subprocess.DEVNULL, timeout=10,
        ).strip()
        tags = subprocess.check_output(
            ["git", "-C", str(root), "tag", "--points-at", "HEAD"], text=True,
            stderr=subprocess.DEVNULL, timeout=10,
        ).split()
        info["tag"] = tags[0] if tags else None
    except Exception:
        pass
    return info


class TrajectoryRecorder:
    def __init__(self, out_dir: Path, match_id: str, scenario: str, rules: dict,
                 seed: int, players: list, network_meta: dict, git: dict,
                 started_utc: str):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=False)
        (self.out_dir / "frames").mkdir()
        self.match_id = match_id
        self.scenario = scenario
        self.rules = normalise_rules(rules)
        self.seed = int(seed)
        self.players = players
        self.network_meta = network_meta
        self.git = git
        self.started_utc = started_utc
        self.frame_every = int(self.rules["frame_every_n_ticks"])
        self.tick_rate = int(self.rules["tick_rate_hz"])
        self._inputs_fh = open(self.out_dir / "inputs.jsonl", "w", encoding="utf-8", newline="\n")
        self._states_fh = open(self.out_dir / "states.jsonl", "w", encoding="utf-8", newline="\n")
        self._events_fh = open(self.out_dir / "events.jsonl", "w", encoding="utf-8", newline="\n")
        self.rows = []
        self.frame_rows = []
        self.events_count = 0
        self.missed_inputs = 0
        self.states_count = 0
        self.input_rows = 0
        self.tick_count = 0
        self.final_state = None

    def add_event(self, event: dict):
        self._events_fh.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.events_count += 1

    def record_tick(self, tick: int, state: dict, inputs: dict, received: dict,
                    arrival_ms: dict, wall_ms: float, frame_img: Image.Image | None):
        h = state_hash(state)
        self._states_fh.write(json.dumps({
            "tick": tick, "hash": h, "wall_ms": round(float(wall_ms), 3), "state": state,
        }, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.states_count += 1

        keys_out = {}
        text_out = {}
        for slot in (1, 2):
            row = inputs.get(str(slot)) or inputs.get(slot) or {}
            keys_out[str(slot)] = normalise_keys(row)
            text_out[str(slot)] = keys_to_str(row)
        self._inputs_fh.write(json.dumps({
            "tick": tick,
            "inputs": keys_out,
            "inputs_text": text_out,
            "received": {"1": bool(received.get("1", True)), "2": bool(received.get("2", True))},
            "arrival_ms": {
                "1": round(float(arrival_ms.get("1", 0.0)), 3),
                "2": round(float(arrival_ms.get("2", 0.0)), 3),
            },
        }, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.input_rows += 1
        if not received.get("1", True):
            self.missed_inputs += 1
        if not received.get("2", True):
            self.missed_inputs += 1

        frame_file = ""
        if frame_img is not None:
            name = "frame_%05d.png" % tick
            path = self.out_dir / "frames" / name
            buf = io.BytesIO()
            frame_img.save(buf, format="PNG", compress_level=6)
            data = buf.getvalue()
            path.write_bytes(data)
            frame_file = "frames/" + name
            self.frame_rows.append({
                "tick": tick,
                "file": frame_file,
                "file_sha256": hashlib.sha256(data).hexdigest(),
                "pixels_sha256": hashlib.sha256(frame_img.convert("RGB").tobytes()).hexdigest(),
                "width": frame_img.width,
                "height": frame_img.height,
                "state_hash": h,
            })

        scores = [int(p["score"]) for p in state["players"]]
        self.rows.append([
            tick,
            round(tick * 1000.0 / self.tick_rate, 3),
            frame_file,
            text_out["1"],
            text_out["2"],
            scores[0],
            scores[1],
            h,
        ])
        self.tick_count = tick
        self.final_state = state

    def finalize(self, result: dict, ended_utc: str, extra_network: dict | None = None):
        self._inputs_fh.close()
        self._states_fh.close()
        self._events_fh.close()

        with open(self.out_dir / "frames.jsonl", "w", encoding="utf-8", newline="\n") as fh:
            for row in self.frame_rows:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

        with open(self.out_dir / "trajectory.csv", "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow([
                "tick", "time_ms", "frame_file", "input_p1", "input_p2",
                "score_p1", "score_p2", "state_hash",
            ])
            writer.writerows(self.rows)

        files = {
            "inputs": "inputs.jsonl",
            "states": "states.jsonl",
            "events": "events.jsonl",
            "frames_index": "frames.jsonl",
            "trajectory_csv": "trajectory.csv",
            "frames_dir": "frames/",
        }
        file_hashes = {}
        for key in ("inputs", "states", "events", "frames_index", "trajectory_csv"):
            rel = files[key]
            file_hashes[rel] = sha256_file(self.out_dir / rel)

        network = dict(self.network_meta)
        if extra_network:
            network.update(extra_network)

        manifest = {
            "schema": SCHEMA,
            "material_type": "multiplayer_playthrough_trajectory",
            "match_id": self.match_id,
            "scenario": self.scenario,
            "created_utc": self.started_utc,
            "ended_utc": ended_utc,
            "game": {
                "id": self.rules.get("game_id", "core-rush"),
                "title": self.rules.get("game_title", "Core Rush"),
                "version": self.rules.get("version"),
                "git_commit": self.git.get("commit"),
                "git_dirty": self.git.get("dirty"),
                "git_tag": self.git.get("tag"),
                "git_branch": self.git.get("branch"),
                "renderer": RENDERER_VERSION,
                "rules": self.rules,
                "rules_hash": rules_hash(self.rules),
                "seed": self.seed,
                "tick_rate_hz": self.tick_rate,
                "frame_rate_hz": self.tick_rate / self.frame_every,
                "frame_every_n_ticks": self.frame_every,
            },
            "players": self.players,
            "network": network,
            "result": result,
            "alignment": {
                "tick_origin": 0,
                "state_semantics": "state[t] is the state after applying inputs[t]; inputs[0] is empty",
                "frame_rule": "the frame at tick t renders state[t]; frames are captured when t % frame_every_n_ticks == 0",
                "input_rule": "inputs.jsonl tick t is exactly the input object used by step() to produce state[t]",
                "result_rule": "scores, positions, winner and end_reason are fields of state[t]",
                "replay_rule": "start from state[0], apply inputs[1..N] in order, and compare every state hash and re-rendered frame",
                "index_file": "trajectory.csv",
            },
            "counts": {
                "ticks": self.tick_count,
                "states": self.states_count,
                "input_rows": self.input_rows,
                "frames": len(self.frame_rows),
                "events": self.events_count,
                "missed_inputs": self.missed_inputs,
            },
            "files": files,
            "file_hashes": file_hashes,
        }
        with open(self.out_dir / "manifest.json", "w", encoding="utf-8", newline="\n") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        return manifest
