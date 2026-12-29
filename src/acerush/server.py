"""Authoritative Core Rush server with aligned trajectory recording.

Two independent TCP clients join, the server ticks at the rules' tick rate,
applies client inputs, renders frames, and writes a trajectory folder.  The
server process is the single writer, so network arrival order can never change
the recorded operation/result alignment.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import PROTOCOL_VERSION
from .protocol import read_message, send_message
from .recorder import TrajectoryRecorder, git_info, utc_now
from .render import render_frame
from .rules import EMPTY_KEYS, default_rules, normalise_keys, normalise_rules
from .sim import CoreRushSim


@dataclass
class Session:
    slot: int
    name: str
    strategy: str
    sock: socket.socket
    addr: tuple
    file: object
    joined_utc: str
    input_buffer: dict = field(default_factory=dict)
    input_packets: int = 0
    late_inputs: int = 0
    duplicates: int = 0
    connected: bool = True


def _reader(session: Session, condition: threading.Condition, total_ticks: int,
            applied: list, pending: list):
    try:
        while True:
            message = read_message(session.file)
            if message is None:
                break
            if message.get("type") == "input":
                try:
                    tick = int(message.get("tick"))
                    keys = normalise_keys(message.get("keys"))
                except (TypeError, ValueError):
                    continue
                with condition:
                    session.input_packets += 1
                    if tick < 1 or tick > total_ticks or tick <= applied[0]:
                        session.late_inputs += 1
                    elif tick in session.input_buffer:
                        session.duplicates += 1
                    else:
                        session.input_buffer[tick] = keys
                    condition.notify_all()
            elif message.get("type") == "bye":
                break
    except Exception:
        pass
    finally:
        with condition:
            session.connected = False
            pending.append({
                "tick": applied[0], "type": "client_disconnected",
                "player": session.slot, "name": session.name, "utc": utc_now(),
            })
            condition.notify_all()


def _session_network(sessions):
    return [
        {
            "slot": s.slot,
            "name": s.name,
            "strategy": s.strategy,
            "remote": "%s:%d" % (s.addr[0], int(s.addr[1])),
            "joined_utc": s.joined_utc,
        }
        for s in sessions
    ]


def run_server(args) -> int:
    rules = default_rules(args.game_version)
    if args.ticks is not None:
        rules["total_ticks"] = int(args.ticks)
    if args.win_score is not None:
        rules["win_score"] = int(args.win_score)
    rules = normalise_rules(rules)
    total_ticks = int(rules["total_ticks"])
    tick_rate = int(rules["tick_rate_hz"])
    frame_every = int(rules["frame_every_n_ticks"])

    out_dir = Path(args.out) / args.match_id
    if out_dir.exists():
        print(json.dumps({"event": "error", "error": "output folder exists", "path": str(out_dir)}), flush=True)
        return 2

    git = git_info()
    started_utc = utc_now()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((args.host, int(args.port)))
    listener.listen(4)
    listener.settimeout(float(args.accept_timeout))
    port = listener.getsockname()[1]
    print(json.dumps({
        "event": "listening", "host": args.host, "port": port,
        "match_id": args.match_id, "rules_hash": None,
    }), flush=True)

    sessions = []
    recorder = None
    condition = threading.Condition()
    applied = [0]
    pending = []
    state = None
    result = None
    start_monotonic = None
    try:
        used_slots = set()
        for _ in range(2):
            conn, addr = listener.accept()
            conn.settimeout(10.0)
            file_obj = conn.makefile("rb")
            join = read_message(file_obj)
            conn.settimeout(None)
            if not join or join.get("type") != "join":
                conn.close()
                raise RuntimeError("client did not send a join message")
            requested_slot = join.get("slot")
            if requested_slot not in (1, 2) or requested_slot in used_slots:
                slot = next(index for index in (1, 2) if index not in used_slots)
            else:
                slot = requested_slot
            used_slots.add(slot)
            sessions.append(Session(
                slot=slot,
                name=str(join.get("name") or ("client%d" % slot))[:40],
                strategy=str(join.get("strategy") or "manual")[:40],
                sock=conn,
                addr=addr,
                file=file_obj,
                joined_utc=utc_now(),
            ))
        # Deterministic metadata order regardless of TCP accept order.
        sessions.sort(key=lambda session: session.slot)

        network_meta = {
            "protocol": "ndjson-tcp/1",
            "bind": "%s:%d" % (args.host, port),
            "input_lead_ticks": int(rules["input_lead_ticks"]),
            "input_wait_ms": int(args.input_wait_ms),
            "protocol_version": PROTOCOL_VERSION,
            "server_start_utc": started_utc,
            "clients": _session_network(sessions),
        }
        players = [
            {
                "slot": s.slot, "name": s.name, "strategy": s.strategy,
                "remote": "%s:%d" % (s.addr[0], int(s.addr[1])),
            }
            for s in sessions
        ]
        recorder = TrajectoryRecorder(
            out_dir=out_dir, match_id=args.match_id, scenario=args.scenario,
            rules=rules, seed=args.seed, players=players,
            network_meta=network_meta, git=git, started_utc=started_utc,
        )
        for session in sessions:
            recorder.add_event({
                "tick": 0, "type": "network_join", "player": session.slot,
                "name": session.name, "strategy": session.strategy,
                "remote": "%s:%d" % (session.addr[0], int(session.addr[1])),
                "utc": session.joined_utc,
            })

        sim = CoreRushSim(rules, args.seed)
        state = sim.state
        render_meta = {
            "match_id": args.match_id,
            "version": rules["version"],
            "rules": rules,
            "names": {str(s.slot): s.name for s in sessions},
        }
        initial_empty = {"1": dict(EMPTY_KEYS), "2": dict(EMPTY_KEYS)}
        initial_frame = render_frame(state, initial_empty, render_meta)
        recorder.record_tick(
            tick=0, state=state, inputs=initial_empty,
            received={"1": True, "2": True},
            arrival_ms={"1": 0.0, "2": 0.0}, wall_ms=0.0, frame_img=initial_frame,
        )

        for session in sessions:
            send_message(session.sock, {
                "type": "welcome",
                "player": session.slot,
                "match_id": args.match_id,
                "protocol_version": PROTOCOL_VERSION,
                "rules": rules,
                "initial_state": state,
                "lead_ticks": int(rules["input_lead_ticks"]),
                "input_lead_ticks": int(rules["input_lead_ticks"]),
                "tick_rate_hz": tick_rate,
                "total_ticks": total_ticks,
            })

        threads = []
        for session in sessions:
            thread = threading.Thread(
                target=_reader,
                args=(session, condition, total_ticks, applied, pending),
                daemon=True,
            )
            thread.start()
            threads.append(thread)

        start_monotonic = time.monotonic()
        last_tick = 0
        for tick in range(1, total_ticks + 1):
            scheduled = start_monotonic + tick / float(tick_rate)
            deadline = max(time.monotonic(), scheduled) + float(args.input_wait_ms) / 1000.0
            with condition:
                while True:
                    ready = all(tick in s.input_buffer for s in sessions)
                    now = time.monotonic()
                    if ready or now >= deadline:
                        break
                    condition.wait(timeout=min(0.005, max(0.0, deadline - now)))
                now = time.monotonic()
                inputs = {}
                received = {}
                arrival = {}
                for session in sessions:
                    keys = session.input_buffer.pop(tick, None)
                    key = str(session.slot)
                    if keys is None:
                        keys = dict(EMPTY_KEYS)
                        received[key] = False
                        arrival[key] = 0.0
                    else:
                        received[key] = True
                        arrival[key] = round((now - start_monotonic) * 1000.0, 3)
                    inputs[key] = keys
                applied[0] = tick
                drained = pending[:]
                pending.clear()

            for event in drained:
                recorder.add_event(event)
            for slot_key, ok in received.items():
                if not ok:
                    recorder.add_event({
                        "tick": tick, "type": "missed_input",
                        "player": int(slot_key), "wait_ms": int(args.input_wait_ms),
                    })

            state, events = sim.step(inputs)
            for event in events:
                recorder.add_event(event)

            frame_img = None
            if tick % frame_every == 0:
                frame_img = render_frame(state, inputs, render_meta)
            wall_ms = (time.monotonic() - start_monotonic) * 1000.0
            recorder.record_tick(
                tick=tick, state=state, inputs=inputs, received=received,
                arrival_ms=arrival, wall_ms=wall_ms, frame_img=frame_img,
            )

            payload = (json.dumps(
                {"type": "state", "tick": tick, "state": state},
                ensure_ascii=False, separators=(",", ":"),
            ) + "\n").encode("utf-8")
            for session in sessions:
                if not session.connected:
                    continue
                try:
                    session.sock.sendall(payload)
                except OSError:
                    session.connected = False
                    recorder.add_event({
                        "tick": tick, "type": "client_send_failed",
                        "player": session.slot, "utc": utc_now(),
                    })

            last_tick = tick
            if state["finished"]:
                break
            remaining = scheduled - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)

        scores = [int(p["score"]) for p in state["players"]]
        end_monotonic = time.monotonic()
        result = {
            "winner": state["winner"],
            "scores": scores,
            "ticks": int(state["tick"]),
            "duration_ms": round(int(state["tick"]) * 1000.0 / tick_rate, 3),
            "wall_duration_ms": round((end_monotonic - start_monotonic) * 1000.0, 3),
            "end_reason": state["end_reason"],
            "finished": bool(state["finished"]),
            "final_state_hash": None,
        }
        from .sim import state_hash
        result["final_state_hash"] = state_hash(state)

        with condition:
            drained = pending[:]
            pending.clear()
        for event in drained:
            recorder.add_event(event)
        recorder.add_event({
            "tick": int(state["tick"]), "type": "server_match_complete",
            "result": result, "utc": utc_now(),
        })

        extra_network = {
            "server_end_utc": utc_now(),
            "clients": [
                {
                    "slot": s.slot, "name": s.name, "strategy": s.strategy,
                    "remote": "%s:%d" % (s.addr[0], int(s.addr[1])),
                    "joined_utc": s.joined_utc,
                    "input_packets": s.input_packets,
                    "late_inputs": s.late_inputs,
                    "duplicate_inputs": s.duplicates,
                    "connected_at_end": bool(s.connected),
                }
                for s in sessions
            ],
            "missed_inputs": recorder.missed_inputs,
            "last_tick": last_tick,
        }
        manifest = recorder.finalize(result, utc_now(), extra_network)

        end_payload = (json.dumps(
            {"type": "end", "match_id": args.match_id, "result": result},
            ensure_ascii=False, separators=(",", ":"),
        ) + "\n").encode("utf-8")
        for session in sessions:
            try:
                session.sock.sendall(end_payload)
            except OSError:
                pass
            try:
                session.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                session.sock.close()
            except OSError:
                pass
        for thread in threads:
            thread.join(timeout=1.0)
        listener.close()

        summary = {
            "event": "done",
            "match_id": args.match_id,
            "path": str(out_dir),
            "result": result,
            "counts": manifest["counts"],
            "network": {
                "clients": [
                    {"slot": c["slot"], "name": c["name"], "remote": c["remote"],
                     "input_packets": c["input_packets"]}
                    for c in manifest["network"]["clients"]
                ],
                "missed_inputs": manifest["network"]["missed_inputs"],
            },
            "manifest": str(out_dir / "manifest.json"),
        }
        print(json.dumps(summary, ensure_ascii=False, separators=(",", ":")), flush=True)
        return 0
    except Exception as exc:
        print(json.dumps({
            "event": "error", "error": "%s: %s" % (type(exc).__name__, exc),
            "match_id": args.match_id,
        }, ensure_ascii=False), flush=True)
        for session in sessions:
            try:
                session.sock.close()
            except OSError:
                pass
        try:
            listener.close()
        except OSError:
            pass
        return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Core Rush authoritative server / recorder")
    parser.add_argument("--out", required=True, help="root folder for trajectory folders")
    parser.add_argument("--match-id", required=True)
    parser.add_argument("--scenario", default="ranked-duel")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--game-version", default="0.2.0", help="rule-set version to record under")
    parser.add_argument("--ticks", type=int, default=None, help="override total_ticks")
    parser.add_argument("--win-score", type=int, default=None, help="override win_score")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--accept-timeout", type=float, default=60.0)
    parser.add_argument("--input-wait-ms", type=float, default=400.0)
    args = parser.parse_args(argv)
    return run_server(args)


if __name__ == "__main__":
    sys.exit(main())
