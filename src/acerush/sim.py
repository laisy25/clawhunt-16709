"""Deterministic Core Rush simulation.

One ``step`` consumes the inputs for exactly one tick and returns the complete
new state plus the events that happened during that tick.  The state after tick
``t`` (``state["tick"] == t``) is produced by applying ``inputs[t]``.  This is
the alignment contract used by every trajectory in this project:

    frame[t]  = render(state[t])
    inputs[t] = the inputs passed to step() to produce state[t]
    result[t] = scores/winner/positions inside state[t]

Replaying inputs 1..N from the initial state must reproduce every state hash.
"""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass

from .rules import (
    DIR_VEC, EMPTY_KEYS, VEC_DIR, canonical_json, keys_to_str, normalise_keys,
    normalise_rules, rules_hash,
)


class XorShift32:
    """Small, language-independent PRNG (no dependence on Python's random)."""

    MASK = 0xFFFFFFFF

    def __init__(self, seed: int):
        state = int(seed) & self.MASK
        self.state = state if state else 0x9E3779B9

    def next_u32(self) -> int:
        x = self.state
        x ^= (x << 13) & self.MASK
        x ^= x >> 17
        x ^= (x << 5) & self.MASK
        self.state = x & self.MASK
        return self.state

    def randrange(self, n: int) -> int:
        if n <= 0:
            raise ValueError("randrange requires n > 0")
        return self.next_u32() % n


def state_hash(state: dict) -> str:
    return hashlib.sha256(canonical_json(state).encode("utf-8")).hexdigest()


class CoreRushSim:
    def __init__(self, rules: dict, seed: int):
        self.rules = normalise_rules(rules)
        self.seed = int(seed) & 0xFFFFFFFF
        self.width = self.rules["width"]
        self.height = self.rules["height"]
        self.wall_set = frozenset(tuple(w) for w in self.rules["walls"])
        self.rng = XorShift32(self.seed)
        self.state = self._initial_state()

    # -- helpers ---------------------------------------------------------
    def is_wall(self, x: int, y: int) -> bool:
        return (x, y) in self.wall_set

    def _initial_state(self) -> dict:
        players = []
        for index, slot in enumerate((1, 2)):
            x, y = self.rules["starts"][index]
            players.append({
                "slot": slot,
                "x": int(x),
                "y": int(y),
                "dir": self.rules["start_dirs"][index],
                "score": 0,
                "stun_until": 0,
                "next_fire": 0,
            })
        return {
            "tick": 0,
            "seed": self.seed,
            "players": players,
            "coins": [],
            "projectiles": [],
            "winner": None,
            "finished": False,
            "end_reason": None,
            "rng": self.rng.state,
        }

    @property
    def rules_hash(self) -> str:
        return rules_hash(self.rules)

    # -- simulation ------------------------------------------------------
    def step(self, inputs: dict | None = None):
        """Advance one tick.  ``inputs`` maps slot ("1"/"2" or 1/2) to keys."""
        r = self.rules
        s = copy.deepcopy(self.state)
        t = s["tick"] + 1
        s["tick"] = t

        players = s["players"]
        coins = [tuple(c) for c in s["coins"]]
        projectiles = s["projectiles"]
        events = []

        supplied = {}
        for slot in (1, 2):
            value = None
            if inputs:
                if str(slot) in inputs:
                    value = inputs[str(slot)]
                elif slot in inputs:
                    value = inputs[slot]
            supplied[slot] = normalise_keys(value)

        players_by_slot = {p["slot"]: p for p in players}
        stunned = {slot: t <= players_by_slot[slot]["stun_until"] for slot in (1, 2)}

        # 1. Decide movement and fire intent.
        moves = {}
        fire_intent = {}
        for slot in (1, 2):
            p = players_by_slot[slot]
            keys = supplied[slot]
            if stunned[slot]:
                moves[slot] = None
                fire_intent[slot] = False
                continue
            dx = dy = 0
            if keys["left"]:
                dx, dy = -1, 0
            elif keys["right"]:
                dx, dy = 1, 0
            elif keys["up"]:
                dx, dy = 0, -1
            elif keys["down"]:
                dx, dy = 0, 1
            if dx or dy:
                direction = VEC_DIR[(dx, dy)]
                p["dir"] = direction
                moves[slot] = (dx, dy)
            else:
                moves[slot] = None
            fire_intent[slot] = bool(keys["fire"]) and t >= p["next_fire"]

        # 2. Resolve simultaneous movement with collision/swap blocking.
        old = {slot: (players_by_slot[slot]["x"], players_by_slot[slot]["y"]) for slot in (1, 2)}
        target = {}
        for slot in (1, 2):
            move = moves[slot]
            if move:
                target[slot] = (old[slot][0] + move[0], old[slot][1] + move[1])
            else:
                target[slot] = old[slot]
        conflict = False
        priority_slot = None
        contested = None
        if target[1] == target[2]:
            conflict = True
            contested = target[1]
            # Fair deterministic tie-break: the priority slot alternates by tick
            # parity.  The other player waits this tick; the next tick both bots
            # re-plan from the new state, which prevents livelock on a shared
            # target cell.  The priority player may not enter a cell still held
            # by the waiting player.
            priority_slot = 1 if t % 2 == 0 else 2
            loser = 2 if priority_slot == 1 else 1
            target[loser] = old[loser]
            if target[priority_slot] == old[loser]:
                target[priority_slot] = old[priority_slot]
        if conflict:
            events.append({"tick": t, "type": "move_conflict",
                           "priority": priority_slot, "at": contested})

        moved_ok = {}
        for slot in (1, 2):
            p = players_by_slot[slot]
            nx, ny = target[slot]
            moved_ok[slot] = False
            if (nx, ny) != old[slot] and not self.is_wall(nx, ny):
                p["x"], p["y"] = nx, ny
                moved_ok[slot] = True
            elif (nx, ny) != old[slot]:
                events.append({"tick": t, "type": "move_blocked", "player": slot, "at": [nx, ny]})

        # 3. Fire projectiles from the (possibly moved) position, then move all
        #    projectiles one cell in the same tick.
        for slot in (1, 2):
            if not fire_intent[slot]:
                continue
            p = players_by_slot[slot]
            dx, dy = DIR_VEC[p["dir"]]
            projectiles.append({
                "owner": slot, "x": p["x"], "y": p["y"], "dx": dx, "dy": dy,
            })
            p["next_fire"] = t + r["fire_cooldown_ticks"]
            events.append({
                "tick": t, "type": "fire", "player": slot,
                "at": [p["x"], p["y"]], "dir": p["dir"],
            })

        # 4. Coin pickups use the post-move positions.
        for slot in (1, 2):
            p = players_by_slot[slot]
            cell = (p["x"], p["y"])
            if cell in coins:
                coins.remove(cell)
                p["score"] += r["scoring"]["coin"]
                events.append({
                    "tick": t, "type": "coin_pickup", "player": slot,
                    "coin": [cell[0], cell[1]], "score": p["score"],
                })

        # 5. Move projectiles, resolve wall and player hits.
        survivors = []
        for pr in projectiles:
            nx = pr["x"] + pr["dx"] * r["projectile_step"]
            ny = pr["y"] + pr["dy"] * r["projectile_step"]
            if self.is_wall(nx, ny):
                events.append({
                    "tick": t, "type": "projectile_blocked", "owner": pr["owner"],
                    "at": [nx, ny],
                })
                continue
            hit = None
            for slot in (1, 2):
                p = players_by_slot[slot]
                if (p["x"], p["y"]) == (nx, ny):
                    hit = slot
                    break
            if hit is not None and hit != pr["owner"]:
                target_player = players_by_slot[hit]
                target_player["score"] = max(
                    0, target_player["score"] + r["scoring"]["hit_penalty"]
                )
                target_player["stun_until"] = max(
                    target_player["stun_until"], t + r["stun_ticks"]
                )
                events.append({
                    "tick": t, "type": "hit", "shooter": pr["owner"],
                    "target": hit, "at": [nx, ny],
                    "score": target_player["score"],
                    "stun_until": target_player["stun_until"],
                    "stun_ticks": int(target_player["stun_until"]) - t,
                })
                continue
            if hit is not None and hit == pr["owner"]:
                # Own projectile can never hurt its owner; it is consumed so it
                # cannot loop forever inside a player.
                events.append({
                    "tick": t, "type": "projectile_owner_contact",
                    "owner": pr["owner"], "at": [nx, ny],
                })
                continue
            survivors.append({
                "owner": pr["owner"], "x": nx, "y": ny,
                "dx": pr["dx"], "dy": pr["dy"],
            })
        projectiles = survivors

        # 6. Spawn a coin on the interval if the board is not full.
        if t % r["spawn_interval_ticks"] == 0 and len(coins) < r["max_coins"]:
            occupied = set(coins)
            occupied.update((players_by_slot[slot]["x"], players_by_slot[slot]["y"]) for slot in (1, 2))
            occupied.update((pr["x"], pr["y"]) for pr in projectiles)
            candidates = []
            for y in range(self.height):
                for x in range(self.width):
                    cell = (x, y)
                    if cell in occupied:
                        continue
                    if r["coin_spawn_avoids_walls"] and self.is_wall(x, y):
                        continue
                    candidates.append(cell)
            if candidates:
                index = self.rng.randrange(len(candidates))
                coin = candidates[index]
                coins.append(coin)
                events.append({
                    "tick": t, "type": "coin_spawn",
                    "coin": [coin[0], coin[1]],
                    "candidate_index": index,
                    "candidate_count": len(candidates),
                    "on_wall": self.is_wall(coin[0], coin[1]),
                })

        # 7. Match end conditions.
        scores = [players_by_slot[slot]["score"] for slot in (1, 2)]
        if s["winner"] is None:
            winner = None
            end_reason = None
            if max(scores) >= r["win_score"]:
                end_reason = "win_score"
            elif t >= r["total_ticks"]:
                end_reason = "time_cap"
            if end_reason is not None:
                if scores[0] == scores[1]:
                    winner = "tie"
                else:
                    winner = 1 if scores[0] > scores[1] else 2
                s["winner"] = winner
                s["finished"] = True
                s["end_reason"] = end_reason
                events.append({
                    "tick": t, "type": "match_end", "winner": winner,
                    "score": scores, "reason": end_reason,
                })

        s["coins"] = [list(c) for c in sorted(coins)]
        s["projectiles"] = projectiles
        s["rng"] = self.rng.state
        self.state = s
        return copy.deepcopy(s), events

    def drain_inputs_summary(self, inputs: dict | None) -> dict:
        """Compact, human-readable representation of an input row."""
        return {str(slot): keys_to_str(normalise_keys((inputs or {}).get(str(slot)))) for slot in (1, 2)}


@dataclass(frozen=True)
class TrajectorySummary:
    ticks: int
    final_scores: tuple
    winner: object
    end_reason: str
    frame_count: int
