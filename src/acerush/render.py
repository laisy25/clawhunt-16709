"""Deterministic PNG renderer for Core Rush states.

The renderer is a pure function of (state, inputs_for_that_tick, meta).  It is
intentionally drawn from primitives only (no external images, fonts or sprites),
so every frame in every trajectory is generated from the project itself.
"""
from __future__ import annotations

import io
import os

from PIL import Image, ImageDraw, ImageFont

from .rules import keys_to_str, normalise_keys

TILE = 42
SIDEBAR_W = 348
MARGIN = 14

BG = (11, 14, 21)
PANEL = (17, 23, 34)
GRID = (28, 38, 53)
WALL = (45, 59, 84)
WALL_EDGE = (86, 110, 150)
COIN = (255, 209, 102)
COIN_GLOW = (120, 88, 24)
P1 = (34, 211, 238)
P2 = (244, 114, 182)
TEXT = (226, 232, 240)
MUTED = (125, 141, 165)
GOOD = (74, 222, 128)
WARN = (251, 191, 36)

_FONT_CACHE = {}


def _font(size: int):
    font = _FONT_CACHE.get(size)
    if font is None:
        try:
            font = ImageFont.load_default(size=size)
        except Exception:  # Pillow < 10.1
            font = ImageFont.load_default()
        _FONT_CACHE[size] = font
    return font


def _text(draw, xy, text, size, fill, anchor="la"):
    draw.text(xy, str(text), font=_font(size), fill=fill, anchor=anchor)


def _rounded(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def board_pixel(x: int, y: int):
    return MARGIN + x * TILE, MARGIN + y * TILE


def render_frame(state: dict, inputs: dict | None, meta: dict) -> Image.Image:
    """Render one frame.

    ``meta`` keys: match_id, version, rules, names (optional {"1": str, "2": str}).
    """
    rules = meta["rules"]
    width = int(rules["width"])
    height = int(rules["height"])
    board_w = width * TILE
    board_h = height * TILE
    canvas_w = MARGIN * 2 + board_w + SIDEBAR_W
    canvas_h = MARGIN * 2 + board_h

    img = Image.new("RGB", (canvas_w, canvas_h), BG)
    draw = ImageDraw.Draw(img)

    # Board backdrop and grid.
    bx0, by0 = MARGIN, MARGIN
    draw.rectangle([bx0, by0, bx0 + board_w, by0 + board_h], fill=PANEL)
    for gx in range(width + 1):
        x = bx0 + gx * TILE
        draw.line([(x, by0), (x, by0 + board_h)], fill=GRID, width=1)
    for gy in range(height + 1):
        y = by0 + gy * TILE
        draw.line([(bx0, y), (bx0 + board_w, y)], fill=GRID, width=1)

    walls = {tuple(w) for w in rules["walls"]}
    for (wx, wy) in sorted(walls):
        x0, y0 = bx0 + wx * TILE + 2, by0 + wy * TILE + 2
        _rounded(draw, [x0, y0, x0 + TILE - 4, y0 + TILE - 4], 6,
                 fill=WALL, outline=WALL_EDGE, width=1)
        draw.line([(x0 + 6, y0 + 8), (x0 + TILE - 10, y0 + 8)],
                  fill=(70, 88, 120), width=1)

    # Coins.
    for (cx, cy) in state["coins"]:
        px, py = board_pixel(int(cx), int(cy))
        cxp, cyp = px + TILE // 2, py + TILE // 2
        draw.ellipse([cxp - 13, cyp - 13, cxp + 13, cyp + 13], outline=COIN_GLOW, width=3)
        draw.ellipse([cxp - 9, cyp - 9, cxp + 9, cyp + 9], fill=COIN,
                     outline=(255, 244, 200), width=2)
        draw.polygon([(cxp, cyp - 5), (cxp + 5, cyp), (cxp, cyp + 5), (cxp - 5, cyp)],
                     fill=(255, 250, 230))

    # Projectiles.
    for pr in state["projectiles"]:
        px, py = board_pixel(int(pr["x"]), int(pr["y"]))
        cxp, cyp = px + TILE // 2, py + TILE // 2
        color = P1 if pr["owner"] == 1 else P2
        draw.line([(cxp - int(pr["dx"]) * 12, cyp - int(pr["dy"]) * 12), (cxp, cyp)],
                  fill=color, width=3)
        draw.ellipse([cxp - 7, cyp - 7, cxp + 7, cyp + 7], fill=(255, 251, 235),
                     outline=color, width=3)

    # Players.
    for p in state["players"]:
        slot = int(p["slot"])
        px, py = board_pixel(int(p["x"]), int(p["y"]))
        cxp, cyp = px + TILE // 2, py + TILE // 2
        color = P1 if slot == 1 else P2
        stunned = int(state["tick"]) >= 1 and int(state["tick"]) <= int(p["stun_until"])
        if stunned:
            draw.ellipse([cxp - 18, cyp - 18, cxp + 18, cyp + 18], outline=(248, 113, 113), width=3)
        draw.ellipse([cxp - 14, cyp - 14, cxp + 14, cyp + 14], fill=color,
                     outline=(246, 250, 255), width=3)
        dx = {"U": 0, "D": 0, "L": -1, "R": 1}.get(p["dir"], 0)
        dy = {"U": -1, "D": 1, "L": 0, "R": 0}.get(p["dir"], 0)
        draw.line([(cxp, cyp), (cxp + dx * 20, cyp + dy * 20)], fill=(246, 250, 255), width=4)
        _text(draw, (cxp, cyp + 1), "P%d" % slot, 11, (8, 12, 20), anchor="mm")
        if stunned:
            remaining = int(p["stun_until"]) - int(state["tick"])
            _text(draw, (cxp, py + TILE + 6), "STUN %d" % remaining, 11, (252, 165, 165), anchor="mm")

    # Sidebar.
    sx = MARGIN + board_w + 18
    sy = MARGIN
    _text(draw, (sx, sy), "CORE RUSH", 30, TEXT)
    _text(draw, (sx, sy + 36), "multiplayer trajectory  v%s" % meta.get("version", "?"), 12, MUTED)
    _text(draw, (sx, sy + 56), "match  %s" % str(meta.get("match_id", ""))[:24], 12, MUTED)
    _text(draw, (sx, sy + 74), "seed %s   tick %d" % (state.get("seed"), state["tick"]), 12, MUTED)

    tick = int(state["tick"])
    hz = int(rules["tick_rate_hz"])
    _text(draw, (sx, sy + 100), "%.2fs" % (tick / hz), 34, TEXT)
    _text(draw, (sx + 88, sy + 118), "/ %.1fs cap" % (int(rules["total_ticks"]) / hz), 12, MUTED)

    names = meta.get("names") or {}
    y = sy + 152
    draw.line([(sx, y - 8), (sx + SIDEBAR_W - 28, y - 8)], fill=GRID, width=1)
    for p in state["players"]:
        slot = int(p["slot"])
        color = P1 if slot == 1 else P2
        draw.rectangle([sx, y + 2, sx + 8, y + 26], fill=color)
        label = names.get(str(slot)) or ("P%d" % slot)
        _text(draw, (sx + 16, y), label[:18], 14, TEXT)
        _text(draw, (sx + SIDEBAR_W - 40, y - 6), str(p["score"]), 28, color, anchor="ra")
        stun_left = max(0, int(p["stun_until"]) - tick)
        cool_left = max(0, int(p["next_fire"]) - tick)
        status = "dir %s  fire-ready %s" % (p["dir"], "yes" if cool_left == 0 else "in %dt" % cool_left)
        if stun_left:
            status += "  STUN %dt" % stun_left
        _text(draw, (sx + 16, y + 28), status, 11, WARN if stun_left else MUTED)
        y += 64

    _text(draw, (sx, y + 2), "APPLIED INPUT AT THIS TICK", 11, MUTED)
    y += 20
    for slot in (1, 2):
        color = P1 if slot == 1 else P2
        key_row = normalise_keys(((inputs or {}).get(str(slot)) or (inputs or {}).get(slot)))
        _text(draw, (sx, y), "P%d" % slot, 12, color)
        _text(draw, (sx + 34, y), keys_to_str(key_row), 14, TEXT)
        y += 24

    if state.get("finished"):
        banner = "DRAW" if state["winner"] == "tie" else "WINNER  P%s" % state["winner"]
        _rounded(draw, [sx, sy + 300, sx + SIDEBAR_W - 30, sy + 342], 8,
                 fill=(22, 41, 32), outline=GOOD, width=2)
        _text(draw, (sx + 14, sy + 311), banner, 20, GOOD)

    footer_y = canvas_h - MARGIN - 14
    draw.line([(sx, footer_y - 22), (sx + SIDEBAR_W - 28, footer_y - 22)], fill=GRID, width=1)
    _text(draw, (sx, footer_y - 14), "frame=state(tick)  inputs(tick)  result(tick)", 10, MUTED)
    _text(draw, (sx, footer_y + 2), "20 Hz sim / frame every %d ticks" % int(rules["frame_every_n_ticks"]),
          10, MUTED)

    return img


def frame_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


def pixels_sha256(img: Image.Image) -> str:
    import hashlib
    return hashlib.sha256(img.convert("RGB").tobytes()).hexdigest()


def save_frame(img: Image.Image, path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(frame_to_png_bytes(img))
