"""Fast offline scan for BUG-001 under a given rule set (no network, no PNGs).

It emulates the bot clients' input timing exactly: at state[t], each bot chooses
the input for tick t + input_lead_ticks; inputs for ticks 1..lead-1 are empty.
This is the same decision stream the real TCP clients produce, used only to
pick reproducible seeds.  Official evidence always comes from networked runs.

Usage:
  python scripts/scan_wall_coin.py [max_seed] [ticks] [--fixed]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from acerush.bots import choose_input  # noqa: E402
from acerush.rules import default_rules, normalise_rules  # noqa: E402
from acerush.sim import CoreRushSim  # noqa: E402

EMPTY = {"up": False, "down": False, "left": False, "right": False, "fire": False}


def simulate(seed: int, rules: dict, ticks: int):
    sim = CoreRushSim(rules, seed)
    lead = int(rules["input_lead_ticks"])
    planned = {}
    for tick in range(1, lead):
        planned[tick] = {"1": EMPTY, "2": EMPTY}
    planned[lead] = {
        "1": choose_input(sim.state, 1, "hunter", lead, rules),
        "2": choose_input(sim.state, 2, "collector", lead, rules),
    }
    wall_spawns = []
    pickups = 0
    for tick in range(1, ticks + 1):
        inputs = planned.pop(tick, {"1": EMPTY, "2": EMPTY})
        state, events = sim.step(inputs)
        for event in events:
            if event["type"] == "coin_spawn" and event.get("on_wall"):
                wall_spawns.append({"tick": event["tick"], "coin": event["coin"]})
            if event["type"] == "coin_pickup":
                pickups += 1
        target = tick + lead
        if target <= ticks:
            planned[target] = {
                "1": choose_input(state, 1, "hunter", target, rules),
                "2": choose_input(state, 2, "collector", target, rules),
            }
        if state["finished"]:
            break
    return {"seed": seed, "ticks": state["tick"], "wall_spawns": wall_spawns,
            "pickups": pickups, "scores": [p["score"] for p in state["players"]],
            "winner": state["winner"]}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    fixed = "--fixed" in sys.argv
    max_seed = int(args[0]) if len(args) > 0 else 50
    ticks = int(args[1]) if len(args) > 1 else 150
    rules = default_rules("0.1.0")
    if not fixed:
        rules["coin_spawn_avoids_walls"] = False
    else:
        rules["coin_spawn_avoids_walls"] = True
    rules["total_ticks"] = ticks
    rules = normalise_rules(rules)
    found = []
    for seed in range(1, max_seed + 1):
        result = simulate(seed, rules, ticks)
        if result["wall_spawns"]:
            found.append(result)
        if fixed and seed <= 5:
            print("fixed-check seed=%d wall_spawns=%d pickups=%d scores=%s" % (
                seed, len(result["wall_spawns"]), result["pickups"], result["scores"]))
    print("rule coin_spawn_avoids_walls=%s; seeds=%d..%d ticks=%d; wall_coin_seeds=%d" % (
        rules["coin_spawn_avoids_walls"], 1, max_seed, ticks, len(found)))
    for result in found[:10]:
        print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
