"""Core Rush bot client: connects over TCP, plays a policy, reports a summary."""
from __future__ import annotations

import argparse
import json
import socket
import sys
import time

from .bots import STRATEGIES, choose_input
from .protocol import read_message, send_message
from .rules import EMPTY_KEYS


def run_client(host: str, port: int, name: str, strategy: str,
               requested_slot: int | None = None,
               connect_timeout: float = 30.0, idle_timeout: float = 15.0) -> dict:
    deadline = time.time() + connect_timeout
    sock = None
    while time.time() < deadline:
        try:
            sock = socket.create_connection((host, port), timeout=2.0)
            break
        except OSError:
            time.sleep(0.05)
    if sock is None:
        raise SystemExit("could not connect to %s:%s" % (host, port))
    sock.settimeout(idle_timeout)
    reader = sock.makefile("rb")
    send_message(sock, {
        "type": "join", "protocol": 1, "name": name, "strategy": strategy,
        "slot": requested_slot,
    })
    welcome = read_message(reader)
    if not welcome or welcome.get("type") != "welcome":
        raise SystemExit("no welcome: %r" % (welcome,))
    slot = int(welcome["player"])
    if requested_slot is not None and slot != requested_slot:
        raise SystemExit("server assigned slot %d but slot %d was requested"
                         % (slot, requested_slot))
    lead = int(welcome["input_lead_ticks"])
    rules = welcome["rules"]
    state = welcome["initial_state"]

    seq = 0
    sent = 0

    def send_input(tick: int, keys: dict):
        nonlocal seq, sent
        seq += 1
        send_message(sock, {"type": "input", "tick": int(tick), "seq": seq, "keys": keys})
        sent += 1

    empty = {"up": False, "down": False, "left": False, "right": False, "fire": False}
    for tick in range(1, lead):
        send_input(tick, empty)
    send_input(state["tick"] + lead, choose_input(state, slot, strategy, state["tick"] + lead, rules))

    last_state_tick = state["tick"]
    while True:
        message = read_message(reader)
        if message is None:
            break
        kind = message.get("type")
        if kind == "state":
            state = message["state"]
            last_state_tick = int(state["tick"])
            target = last_state_tick + lead
            keys = choose_input(state, slot, strategy, target, rules)
            try:
                send_input(target, keys)
            except OSError:
                break
        elif kind == "end":
            result = message.get("result")
            break
        elif kind == "error":
            raise SystemExit("server error: %s" % message.get("message"))
    else:
        result = None

    try:
        sock.close()
    except OSError:
        pass
    return {
        "name": name,
        "strategy": strategy,
        "slot": slot,
        "match_id": welcome.get("match_id"),
        "inputs_sent": sent,
        "last_state_tick": last_state_tick,
        "result": result,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Core Rush bot client")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--strategy", choices=STRATEGIES, default="hunter")
    parser.add_argument("--slot", type=int, choices=(1, 2), default=None,
                        help="requested player slot; server assigns it if free")
    parser.add_argument("--log", default=None)
    parser.add_argument("--idle-timeout", type=float, default=15.0)
    args = parser.parse_args(argv)
    summary = run_client(args.host, args.port, args.name, args.strategy,
                         requested_slot=args.slot,
                         idle_timeout=args.idle_timeout)
    text = json.dumps(summary, ensure_ascii=False, sort_keys=True)
    if args.log:
        with open(args.log, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    print(text, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
