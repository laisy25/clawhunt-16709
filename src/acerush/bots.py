"""Deterministic bot policies used to play Core Rush matches.

Two policies are provided so trajectories show different decision styles:

* ``hunter``    — turns to face the opponent and fires whenever the opponent is
                  on an unobstructed row/column and the weapon is ready; in
                  between it collects the nearest coin.
* ``collector`` — moves to the nearest coin by BFS and only fires when its
                  movement direction already aims at the opponent.

Both policies avoid an incoming projectile for the next two ticks when a safe
perpendicular step exists.  All tie-breaks are fixed, so a bot run is
reproducible from the state stream alone.
"""
from __future__ import annotations

from collections import deque

from .rules import DIR_VEC

DIR_PRIORITY = ("R", "D", "L", "U")


def _empty():
    return {"up": False, "down": False, "left": False, "right": False, "fire": False}


def _keys_for_dir(direction: str):
    keys = _empty()
    if direction == "U":
        keys["up"] = True
    elif direction == "D":
        keys["down"] = True
    elif direction == "L":
        keys["left"] = True
    elif direction == "R":
        keys["right"] = True
    return keys


def _bfs(start, walls, blocked, width, height):
    """Return (prev, first_step, distance) maps for all reachable cells."""
    prev = {start: None}
    first = {start: None}
    dist = {start: 0}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for direction in DIR_PRIORITY:
            dx, dy = DIR_VEC[direction]
            cell = (cur[0] + dx, cur[1] + dy)
            if not (0 <= cell[0] < width and 0 <= cell[1] < height):
                continue
            if cell in walls or cell in blocked or cell in prev:
                continue
            prev[cell] = cur
            first[cell] = direction if cur == start else first[cur]
            dist[cell] = dist[cur] + 1
            queue.append(cell)
    return prev, first, dist


def _pick_coin_target(state, start, walls, blocked, width, height):
    prev, first, dist = _bfs(start, walls, blocked, width, height)
    coins = sorted((int(c[0]), int(c[1])) for c in state["coins"])
    best = None
    for index, coin in enumerate(coins):
        d = dist.get(coin)
        if d is None:
            continue
        key = (d, index)
        if best is None or key < best[0]:
            best = (key, coin, first[coin])
    if best is not None:
        return best[2], best[0][0]
    # No reachable coin: walk to the centre gap and look for one next tick.
    centre = (width // 2, height // 2)
    if centre in walls or centre in blocked:
        return None, None
    if start == centre:
        return None, 0
    return first.get(centre), dist.get(centre)


def _clear_line(a, b, walls, step=1):
    """True when the straight row/column from a to b is free of walls."""
    ax, ay = a
    bx, by = b
    if ax != bx and ay != by:
        return False
    if ax == bx:
        direction = 1 if by > ay else -1
        for y in range(ay + direction, by, direction):
            if (ax, y) in walls:
                return False
        return True
    direction = 1 if bx > ax else -1
    for x in range(ax + direction, bx, direction):
        if (x, ay) in walls:
            return False
    return True


def _aim_direction(own, enemy):
    if own[0] == enemy[0]:
        if enemy[1] < own[1]:
            return "U"
        if enemy[1] > own[1]:
            return "D"
    elif own[1] == enemy[1]:
        if enemy[0] < own[0]:
            return "L"
        if enemy[0] > own[0]:
            return "R"
    return None


def _dodge(state, slot, walls, width, height):
    """Pick a safe perpendicular step when an enemy projectile is closing in."""
    p = state["players"][slot - 1]
    enemy_slot = 2 if slot == 1 else 1
    enemy = state["players"][enemy_slot - 1]
    own = (int(p["x"]), int(p["y"]))
    incoming = None
    for pr in state["projectiles"]:
        if int(pr["owner"]) == slot:
            continue
        dx, dy = int(pr["dx"]), int(pr["dy"])
        px, py = int(pr["x"]), int(pr["y"])
        for step in (1, 2, 3):
            nx, ny = px + dx * step, py + dy * step
            if (nx, ny) == own:
                incoming = (dx, dy)
                break
        if incoming:
            break
    if not incoming:
        return None
    blocked = {(int(enemy["x"]), int(enemy["y"]))}
    candidates = []
    if incoming[0] != 0:  # projectile moves horizontally: step vertically
        candidates = ["U", "D", "L", "R"]
    else:
        candidates = ["R", "L", "U", "D"]
    for direction in candidates:
        dx, dy = DIR_VEC[direction]
        cell = (own[0] + dx, own[1] + dy)
        if not (0 <= cell[0] < width and 0 <= cell[1] < height):
            continue
        if cell in walls or cell in blocked:
            continue
        return direction
    return None


def choose_input(state: dict, slot: int, strategy: str, target_tick: int, rules: dict) -> dict:
    p = state["players"][slot - 1]
    enemy_slot = 2 if slot == 1 else 1
    enemy = state["players"][enemy_slot - 1]
    if target_tick <= int(p["stun_until"]):
        return _empty()

    width, height = int(rules["width"]), int(rules["height"])
    walls = {tuple(w) for w in rules["walls"]}
    own = (int(p["x"]), int(p["y"]))
    enemy_cell = (int(enemy["x"]), int(enemy["y"]))
    blocked = {enemy_cell}

    move_dir, coin_dist = _pick_coin_target(state, own, walls, blocked, width, height)
    dodge_dir = _dodge(state, slot, walls, width, height)
    if dodge_dir:
        move_dir = dodge_dir
    move_dir = move_dir or None

    fire_ready = int(p["next_fire"]) <= target_tick
    aimed_dir = move_dir or p["dir"]
    aim = _aim_direction(own, enemy_cell)
    line_clear = aim is not None and _clear_line(own, enemy_cell, walls)

    keys = _keys_for_dir(move_dir) if move_dir else _empty()

    if strategy == "hunter":
        # A hunter prefers a clean shot over a coin, but only at medium range;
        # it will not stand across the arena trading shots.
        distance = abs(own[0] - enemy_cell[0]) + abs(own[1] - enemy_cell[1])
        if line_clear and fire_ready and distance <= 6 and not dodge_dir:
            keys = _keys_for_dir(aim)
            keys["fire"] = True
            return keys
        if fire_ready and aim is not None and aim == aimed_dir and line_clear and distance <= 6:
            keys["fire"] = True
        return keys

    # collector: never fires; it only runs for coins and dodges projectiles.
    return keys


STRATEGIES = ("hunter", "collector")
