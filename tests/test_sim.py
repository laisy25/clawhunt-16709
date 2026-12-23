"""Unit tests for the deterministic simulation and the BUG-001 regression."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from acerush.rules import default_rules, normalise_rules, sha256_json  # noqa: E402
from acerush.sim import CoreRushSim, state_hash  # noqa: E402


def rules_for(version="0.1.0", **overrides):
    rules = default_rules(version)
    rules.update(overrides)
    return normalise_rules(rules)


def hold(**keys):
    base = {"up": False, "down": False, "left": False, "right": False, "fire": False}
    base.update(keys)
    return base


class SimulationTests(unittest.TestCase):
    def test_initial_state_contract(self):
        sim = CoreRushSim(rules_for(), 42)
        state = sim.state
        self.assertEqual(state["tick"], 0)
        self.assertEqual([(p["x"], p["y"]) for p in state["players"]], [(2, 5), (12, 5)])
        self.assertEqual([p["dir"] for p in state["players"]], ["R", "L"])
        self.assertEqual([p["score"] for p in state["players"]], [0, 0])
        self.assertEqual(state["coins"], [])
        self.assertIsNone(state["winner"])
        self.assertFalse(state["finished"])
        self.assertIsNone(state["end_reason"])
        self.assertEqual(state_hash(state), state_hash(copy.deepcopy(state)))

    def test_movement_wall_block_and_direction(self):
        sim = CoreRushSim(rules_for(), 1)
        for expected_y in (4, 3, 2, 1):
            state, _ = sim.step({"1": hold(up=True), "2": hold()})
            self.assertEqual((state["players"][0]["x"], state["players"][0]["y"]), (2, expected_y))
        self.assertEqual(state["players"][0]["dir"], "U")
        state, events = sim.step({"1": hold(up=True), "2": hold()})
        self.assertEqual((state["players"][0]["x"], state["players"][0]["y"]), (2, 1))
        self.assertTrue(any(e["type"] == "move_blocked" for e in events))

    def test_swap_is_allowed_and_shared_target_alternates(self):
        sim = CoreRushSim(rules_for("0.2.0", total_ticks=20), 3)
        sim.state["players"][0].update(x=2, y=5)
        sim.state["players"][1].update(x=3, y=5)
        state, events = sim.step({"1": hold(right=True), "2": hold(left=True)})
        self.assertEqual(
            [(state["players"][0]["x"], state["players"][0]["y"]),
             (state["players"][1]["x"], state["players"][1]["y"])],
            [(3, 5), (2, 5)],
        )
        self.assertFalse(any(e["type"] == "move_conflict" for e in events))

        sim = CoreRushSim(rules_for("0.2.0", total_ticks=20), 4)
        sim.state["players"][0].update(x=2, y=5)
        sim.state["players"][1].update(x=4, y=5)
        state, events = sim.step({"1": hold(right=True), "2": hold(left=True)})
        conflicts = [e for e in events if e["type"] == "move_conflict"]
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["priority"], 2)  # tick 1: slot 2 has priority
        self.assertEqual((state["players"][0]["x"], state["players"][0]["y"]), (2, 5))
        self.assertEqual((state["players"][1]["x"], state["players"][1]["y"]), (3, 5))

        sim = CoreRushSim(rules_for("0.2.0", total_ticks=20), 5)
        sim.state["players"][0].update(x=2, y=5)
        sim.state["players"][1].update(x=3, y=5)
        state, events = sim.step({"1": hold(right=True), "2": hold()})
        cells = [(p["x"], p["y"]) for p in state["players"]]
        self.assertEqual(len(set(cells)), 2, "players must never overlap")
        self.assertEqual(cells, [(2, 5), (3, 5)])

    def test_coin_pickup(self):
        sim = CoreRushSim(rules_for(), 1)
        sim.state["coins"] = [[3, 5]]
        state, events = sim.step({"1": hold(right=True), "2": hold()})
        self.assertEqual(state["players"][0]["score"], 1)
        self.assertEqual(state["coins"], [])
        pickup = [e for e in events if e["type"] == "coin_pickup"]
        self.assertEqual(len(pickup), 1)
        self.assertEqual(pickup[0]["player"], 1)

    def test_fire_hit_stun_and_recovery(self):
        sim = CoreRushSim(rules_for(), 1)
        sim.state["players"][1]["x"] = 4
        sim.state["players"][1]["y"] = 5
        state, _ = sim.step({"1": hold(fire=True), "2": hold()})
        self.assertEqual(state["tick"], 1)
        self.assertEqual(len(state["projectiles"]), 1)
        self.assertEqual(state["projectiles"][0]["x"], 3)
        state, events = sim.step({"1": hold(), "2": hold()})
        hits = [e for e in events if e["type"] == "hit"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["target"], 2)
        self.assertEqual(hits[0]["at"], [4, 5])
        self.assertEqual(state["players"][1]["score"], 0)
        self.assertEqual(state["players"][1]["stun_until"], 2 + 15)
        self.assertEqual(state["projectiles"], [])
        # Stunned from tick 3 through tick 17 inclusive: movement ignored.
        for _ in range(15):
            state, _ = sim.step({"1": hold(), "2": hold(left=True)})
            self.assertEqual((state["players"][1]["x"], state["players"][1]["y"]), (4, 5))
        self.assertEqual(state["tick"], 17)
        state, _ = sim.step({"1": hold(), "2": hold(left=True)})
        self.assertEqual(state["tick"], 18)
        self.assertEqual((state["players"][1]["x"], state["players"][1]["y"]), (3, 5))

    def test_coin_cannot_be_collected_through_wall(self):
        sim = CoreRushSim(rules_for(), 1)
        sim.state["coins"] = [[2, 1]]
        # P1 starts at (2,5); walking up to (2,2) then continuing lands on row 1 legally.
        for _ in range(4):
            state, _ = sim.step({"1": hold(up=True), "2": hold()})
        self.assertEqual((state["players"][0]["x"], state["players"][0]["y"]), (2, 1))
        self.assertEqual(state["players"][0]["score"], 1)

    def test_replay_is_exact_for_every_tick(self):
        inputs_seq = []
        seed = 2026
        x = 12345
        for tick in range(1, 401):
            x = (1664525 * x + 1013904223) & 0xFFFFFFFF
            choice = x % 4
            keys1 = hold(right=choice == 0, left=choice == 1, up=choice == 2, down=choice == 3)
            keys1["fire"] = (x >> 8) % 5 == 0
            y = x
            choice2 = (y >> 12) % 4
            keys2 = hold(right=choice2 == 0, left=choice2 == 1, up=choice2 == 2, down=choice2 == 3)
            keys2["fire"] = (y >> 20) % 7 == 0
            inputs_seq.append({"1": keys1, "2": keys2})

        forward = CoreRushSim(rules_for(), seed)
        hashes = [state_hash(forward.state)]
        for tick, inputs in enumerate(inputs_seq, start=1):
            state, _ = forward.step(inputs)
            hashes.append(state_hash(state))

        replay = CoreRushSim(rules_for(), seed)
        self.assertEqual(state_hash(replay.state), hashes[0])
        for tick, inputs in enumerate(inputs_seq, start=1):
            state, _ = replay.step(inputs)
            self.assertEqual(state_hash(state), hashes[tick], "tick %d diverged" % tick)
        self.assertEqual(forward.state, replay.state)
        self.assertEqual(forward.state["tick"], 400)

    def test_coin_spawn_bug_v01_places_coin_on_wall(self):
        found = None
        buggy = rules_for("0.1.0", coin_spawn_avoids_walls=False,
                          tick_rate_hz=20, total_ticks=90, spawn_interval_ticks=30)
        self.assertFalse(buggy["coin_spawn_avoids_walls"])
        for seed in range(1, 501):
            sim = CoreRushSim(buggy, seed)
            wall_events = []
            for _ in range(90):
                _, events = sim.step({"1": hold(), "2": hold()})
                wall_events.extend(e for e in events if e["type"] == "coin_spawn" and e["on_wall"])
            if wall_events:
                found = (seed, wall_events[0])
                break
        self.assertIsNotNone(found, "BUG-001 should be reproducible under the v0.1 rule set")
        seed, event = found
        self.assertTrue(event["on_wall"])
        self.assertIn(event["coin"], [w for w in buggy["walls"]])

        fixed = dict(buggy)
        fixed["coin_spawn_avoids_walls"] = True
        sim = CoreRushSim(normalise_rules(fixed), seed)
        wall_spawns = 0
        for _ in range(90):
            _, events = sim.step({"1": hold(), "2": hold()})
            wall_spawns += sum(1 for e in events if e["type"] == "coin_spawn" and e["on_wall"])
        self.assertEqual(wall_spawns, 0)

    def test_no_coin_on_wall_under_fixed_rule(self):
        fixed = rules_for("0.1.0", coin_spawn_avoids_walls=True, total_ticks=300, spawn_interval_ticks=15)
        for seed in range(1, 61):
            sim = CoreRushSim(fixed, seed)
            wall_spawns = 0
            for _ in range(300):
                state, events = sim.step({"1": hold(), "2": hold()})
                wall_spawns += sum(1 for e in events if e["type"] == "coin_spawn" and e["on_wall"])
                for coin in state["coins"]:
                    self.assertNotIn(tuple(coin), {tuple(w) for w in fixed["walls"]})
            self.assertEqual(wall_spawns, 0, "seed %d spawned a wall coin" % seed)

    def test_default_v02_fixes_coin_on_wall(self):
        rules = rules_for("0.2.0")
        self.assertTrue(rules["coin_spawn_avoids_walls"])
        sim = CoreRushSim(rules, 1)
        wall_spawns = 0
        for _ in range(300):
            state, events = sim.step({"1": hold(), "2": hold()})
            wall_spawns += sum(1 for e in events if e["type"] == "coin_spawn" and e["on_wall"])
        self.assertEqual(wall_spawns, 0)

    def test_rules_hash_is_canonical(self):
        a = rules_for("0.1.0")
        b = copy.deepcopy(a)
        b["walls"] = list(reversed(b["walls"]))
        self.assertEqual(sha256_json(normalise_rules(a)), sha256_json(normalise_rules(b)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
