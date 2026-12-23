"""Render a single preview frame (no match needed) for visual inspection."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from acerush.render import render_frame, save_frame  # noqa: E402
from acerush.rules import default_rules  # noqa: E402
from acerush.sim import CoreRushSim  # noqa: E402


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "evidence" / "preview_frame.png")
    rules = default_rules("0.1.0")
    sim = CoreRushSim(rules, 7)
    state = sim.state
    state["coins"] = [[5, 4], [9, 6]]
    state["players"][0]["x"], state["players"][0]["y"] = 4, 5
    state["players"][1]["x"], state["players"][1]["y"] = 10, 5
    inputs = {
        "1": {"up": False, "down": False, "left": False, "right": True, "fire": False},
        "2": {"up": False, "down": False, "left": True, "right": False, "fire": True},
    }
    img = render_frame(state, inputs, {
        "match_id": "preview", "version": rules["version"], "rules": rules,
        "names": {"1": "Alpha", "2": "Bravo"},
    })
    out.parent.mkdir(parents=True, exist_ok=True)
    save_frame(img, str(out))
    print("wrote %s %s" % (out, img.size))


if __name__ == "__main__":
    main()
