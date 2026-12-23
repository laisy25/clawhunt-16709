"""Rule definitions and canonical serialisation for Core Rush.

The rule set is data, not code-internal state: every trajectory records the
exact rules it was produced under, so a trajectory can be replayed and verified
even when the default rule set changes between game versions.
"""
from __future__ import annotations

import copy
import hashlib
import json


DIRS = ("U", "D", "L", "R")
DIR_VEC = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}
VEC_DIR = {v: k for k, v in DIR_VEC.items()}

EMPTY_KEYS = {"up": False, "down": False, "left": False, "right": False, "fire": False}


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(obj) -> str:
    return sha256_text(canonical_json(obj))


def default_walls(width: int = 15, height: int = 11):
    walls = set()
    for x in range(width):
        walls.add((x, 0))
        walls.add((x, height - 1))
    for y in range(height):
        walls.add((0, y))
        walls.add((width - 1, y))
    pillars = [
        (3, 2), (3, 3), (11, 2), (11, 3),
        (3, 7), (3, 8), (11, 7), (11, 8),
        (7, 2), (7, 3), (7, 7), (7, 8),
        (5, 5), (9, 5),
    ]
    walls.update(pillars)
    return sorted([list(w) for w in walls])


def default_rules(version: str = "0.1.0") -> dict:
    """Return the default rule set.

    Version 0.1.0 contains BUG-001: ``coin_spawn_avoids_walls`` is False, so a
    coin may be placed on a wall cell and can never be collected.  Version
    0.2.0 fixes it by setting the flag to True (walls become ineligible).
    """
    return {
        "game_id": "core-rush",
        "game_title": "Core Rush",
        "version": version,
        "width": 15,
        "height": 11,
        "walls": default_walls(),
        "starts": [[2, 5], [12, 5]],
        "start_dirs": ["R", "L"],
        "win_score": 10,
        "total_ticks": 1200,
        "tick_rate_hz": 20,
        "frame_every_n_ticks": 2,
        "spawn_interval_ticks": 30,
        "max_coins": 3,
        "fire_cooldown_ticks": 30,
        "stun_ticks": 15,
        "input_lead_ticks": 3,
        "projectile_step": 1,
        "coin_spawn_avoids_walls": False,
        "scoring": {"coin": 1, "hit_penalty": -1},
    }


def normalise_rules(rules: dict) -> dict:
    rules = copy.deepcopy(rules)
    required = [
        "width", "height", "walls", "starts", "start_dirs", "win_score",
        "total_ticks", "tick_rate_hz", "frame_every_n_ticks",
        "spawn_interval_ticks", "max_coins", "fire_cooldown_ticks",
        "stun_ticks", "input_lead_ticks", "coin_spawn_avoids_walls",
        "scoring",
    ]
    missing = [key for key in required if key not in rules]
    if missing:
        raise ValueError("rules missing fields: %s" % ", ".join(missing))
    rules["walls"] = sorted([list(w) for w in rules["walls"]])
    rules["starts"] = [list(p) for p in rules["starts"]]
    rules["start_dirs"] = [str(d) for d in rules["start_dirs"]]
    rules["scoring"] = {
        "coin": int(rules["scoring"]["coin"]),
        "hit_penalty": int(rules["scoring"]["hit_penalty"]),
    }
    for key in (
        "width", "height", "win_score", "total_ticks", "tick_rate_hz",
        "frame_every_n_ticks", "spawn_interval_ticks", "max_coins",
        "fire_cooldown_ticks", "stun_ticks", "input_lead_ticks",
    ):
        rules[key] = int(rules[key])
    rules["coin_spawn_avoids_walls"] = bool(rules["coin_spawn_avoids_walls"])
    return rules


def rules_hash(rules: dict) -> str:
    return sha256_json(normalise_rules(rules))


def normalise_keys(keys: dict | None) -> dict:
    keys = keys or {}
    return {
        "up": bool(keys.get("up", False)),
        "down": bool(keys.get("down", False)),
        "left": bool(keys.get("left", False)),
        "right": bool(keys.get("right", False)),
        "fire": bool(keys.get("fire", False)),
    }


def keys_from_str(text: str) -> dict:
    text = (text or "").upper()
    return {
        "up": "U" in text,
        "down": "D" in text,
        "left": "L" in text,
        "right": "R" in text,
        "fire": "F" in text,
    }


def keys_to_str(keys: dict | None) -> str:
    k = normalise_keys(keys)
    out = "".join(ch for ch, field in (("U", "up"), ("D", "down"), ("L", "left"), ("R", "right"), ("F", "fire")) if k[field])
    return out or "-"
