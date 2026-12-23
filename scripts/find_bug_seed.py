"""Find a seed that demonstrates BUG-001 (coin spawned on a wall cell) in v0.1.0.

Usage: python scripts/find_bug_seed.py [max_seed]
The scan uses the recorded rule set (coin_spawn_avoids_walls=False) and returns
the first seed whose first coin spawn is on a wall, plus the event details.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from acerush.rules import default_rules, normalise_rules  # noqa: E402
from acerush.sim import CoreRushSim  # noqa: E402


def main():
    max_seed = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    rules = default_rules("0.1.0")
    rules["coin_spawn_avoids_walls"] = False  # reconstruct the historical BUG-001 rule
    rules["total_ticks"] = 90
    rules = normalise_rules(rules)
    empty = {"up": False, "down": False, "left": False, "right": False, "fire": False}
    for seed in range(1, max_seed + 1):
        sim = CoreRushSim(rules, seed)
        for _ in range(90):
            _, events = sim.step({"1": empty, "2": empty})
            for event in events:
                if event["type"] == "coin_spawn" and event["on_wall"]:
                    print(json.dumps({
                        "seed": seed, "event": event,
                        "wall_coin_cell": event["coin"],
                        "total_ticks": rules["total_ticks"],
                    }, ensure_ascii=False))
                    return 0
    print(json.dumps({"found": False, "max_seed": max_seed}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
