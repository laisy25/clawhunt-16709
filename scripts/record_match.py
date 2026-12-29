"""Run one real networked match: server + two independent bot clients.

The server binds 127.0.0.1 on an ephemeral port; each bot is a separate OS
process with its own TCP connection.  The server is the only writer of the
trajectory folder.  Stdout is one JSON object describing the run.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def _tail(text: str, limit: int = 4000):
    text = (text or "").strip()
    return text[-limit:]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Record one networked Core Rush match")
    parser.add_argument("--out", default=str(ROOT / "data" / "trajectories"))
    parser.add_argument("--match-id", required=True)
    parser.add_argument("--scenario", default="ranked-duel")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--game-version", default="0.1.0")
    parser.add_argument("--ticks", type=int, default=None)
    parser.add_argument("--win-score", type=int, default=None)
    parser.add_argument("--bot1-name", default="Alpha")
    parser.add_argument("--bot1-strategy", default="hunter", choices=("hunter", "collector"))
    parser.add_argument("--bot2-name", default="Bravo")
    parser.add_argument("--bot2-strategy", default="collector", choices=("hunter", "collector"))
    parser.add_argument("--input-wait-ms", type=float, default=400.0)
    args = parser.parse_args(argv)

    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + existing if existing else "")
    # Keep child process JSON and the parent's decoding on one encoding even on
    # Windows consoles whose legacy code page is not UTF-8.
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    server_cmd = [
        sys.executable, "-m", "acerush.server",
        "--out", args.out, "--match-id", args.match_id,
        "--scenario", args.scenario, "--seed", str(args.seed),
        "--game-version", args.game_version, "--host", "127.0.0.1", "--port", "0",
        "--accept-timeout", "30", "--input-wait-ms", str(args.input_wait_ms),
    ]
    if args.ticks is not None:
        server_cmd += ["--ticks", str(args.ticks)]
    if args.win_score is not None:
        server_cmd += ["--win-score", str(args.win_score)]

    started = time.time()
    server = subprocess.Popen(
        server_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", cwd=str(ROOT), env=env,
    )
    listening_line = server.stdout.readline()
    if not listening_line:
        _, err = server.communicate(timeout=10)
        print(json.dumps({"event": "runner_error", "error": "server did not start",
                          "stderr": _tail(err)}, ensure_ascii=False))
        return 1
    listening = json.loads(listening_line)
    if listening.get("event") != "listening":
        print(json.dumps({"event": "runner_error", "error": "unexpected server line",
                          "line": listening_line.strip()}, ensure_ascii=False))
        server.kill()
        return 1
    port = int(listening["port"])

    clients = []
    for index, (name, strategy) in enumerate((
        (args.bot1_name, args.bot1_strategy),
        (args.bot2_name, args.bot2_strategy),
    ), start=1):
        cmd = [
            sys.executable, "-m", "acerush.client",
            "--host", "127.0.0.1", "--port", str(port),
            "--name", name, "--strategy", strategy, "--slot", str(index),
            "--idle-timeout", "25",
        ]
        clients.append(subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", cwd=str(ROOT), env=env,
        ))

    total_ticks = args.ticks if args.ticks is not None else 1200
    timeout = total_ticks / 20.0 + 60.0
    server_out, server_err = server.communicate(timeout=timeout)
    client_results = []
    for proc in clients:
        try:
            out, err = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
        line = ""
        for candidate in reversed((out or "").strip().splitlines()):
            if candidate.startswith("{"):
                line = candidate
                break
        parsed = None
        if line:
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                parsed = None
        client_results.append({
            "returncode": proc.returncode,
            "summary": parsed,
            "stdout_tail": _tail(out),
            "stderr_tail": _tail(err),
        })

    done = None
    for line in reversed((server_out or "").strip().splitlines()):
        if line.startswith("{"):
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if parsed.get("event") in ("done", "error"):
                done = parsed
                break

    ok = (
        server.returncode == 0
        and done is not None and done.get("event") == "done"
        and all(c["returncode"] == 0 for c in client_results)
    )
    slots_ok = all(
        c["summary"] is not None and c["summary"].get("slot") == index
        for index, c in enumerate(client_results, start=1)
    )
    ok = ok and slots_ok
    print(json.dumps({
        "event": "run_complete" if ok else "run_failed",
        "match_id": args.match_id,
        "ok": ok,
        "slots_ok": slots_ok,
        "elapsed_seconds": round(time.time() - started, 3),
        "server": {
            "returncode": server.returncode,
            "result": done,
            "stderr_tail": _tail(server_err),
        },
        "clients": client_results,
    }, ensure_ascii=False, separators=(",", ":")))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
