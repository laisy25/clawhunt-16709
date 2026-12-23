"""Newline-delimited JSON over TCP: the wire protocol for Core Rush matches."""
from __future__ import annotations

import json


PROTOCOL = "ndjson-tcp/1"


def encode(message: dict) -> bytes:
    return (json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def send_message(sock, message: dict):
    sock.sendall(encode(message))


def read_message(file_obj):
    line = file_obj.readline()
    if not line:
        return None
    line = line.strip()
    if not line:
        return {}
    return json.loads(line.decode("utf-8") if isinstance(line, bytes) else line)
