"""End-to-end pipeline test: two networked bot clients -> recorder -> verifier.

A 40-tick match runs against the current game version, producing a real
trajectory folder in a temporary directory.  The verifier then replays every
tick, re-renders every frame and checks the network evidence.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from acerush import __version__  # noqa: E402


def run_json_command(cmd, env, timeout):
    completed = subprocess.run(
        cmd, cwd=str(ROOT), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )
    payload = None
    for line in reversed((completed.stdout or "").strip().splitlines()):
        if line.startswith("{"):
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            break
    return completed, payload


@contextmanager
def temp_workspace():
    """Workspace for the E2E match.

    Normally a fresh system temp directory.  In restricted sandboxes the child
    server process may not be allowed into a directory created by the test
    process, so CORE_RUSH_E2E_TMP can point to a pre-created writable root.
    Cleanup is best-effort and never changes a test verdict.
    """
    override = os.environ.get("CORE_RUSH_E2E_TMP")
    if override:
        root = Path(override)
        root.mkdir(parents=True, exist_ok=True)
        yield str(root)
        return
    root = tempfile.mkdtemp(prefix="core-rush-e2e-")
    try:
        yield root
    finally:
        try:
            shutil.rmtree(root)
        except Exception:
            pass


class EndToEndTests(unittest.TestCase):
    def test_record_and_verify_one_short_networked_match(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src") + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        # ignore_cleanup_errors keeps the test result independent of OS/file-lock
        # cleanup problems (e.g. restricted CI sandboxes); assertions still cover
        # a real recorded match and a successful verifier run.
        match_id = "e2e-%d" % os.getpid()
        with temp_workspace() as tmp:
            record = subprocess.run(
                [
                    sys.executable, str(ROOT / "scripts" / "record_match.py"),
                    "--out", tmp, "--match-id", match_id, "--scenario", "e2e-smoke",
                    "--seed", "5", "--game-version", __version__, "--ticks", "40",
                    "--bot1-name", "E2E-Alpha", "--bot1-strategy", "hunter",
                    "--bot2-name", "E2E-Bravo", "--bot2-strategy", "collector",
                ],
                cwd=str(ROOT), env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=90,
            )
            self.assertEqual(record.returncode, 0,
                             (record.stdout or "")[-1500:] + (record.stderr or "")[-1500:])
            run_report = json.loads(
                [l for l in record.stdout.splitlines() if l.startswith("{")][-1]
            )
            self.assertEqual(run_report["event"], "run_complete")
            server = run_report["server"]["result"]
            self.assertEqual(server["event"], "done")
            self.assertEqual(server["counts"]["ticks"], 40)
            self.assertEqual(server["counts"]["missed_inputs"], 0)
            self.assertEqual(len(server["network"]["clients"]), 2)
            self.assertNotEqual(
                server["network"]["clients"][0]["remote"],
                server["network"]["clients"][1]["remote"],
            )

            verify, report = run_json_command(
                [sys.executable, str(ROOT / "scripts" / "verify_trajectory.py"),
                 str(Path(tmp) / match_id)],
                env, timeout=120,
            )
            self.assertEqual(verify.returncode, 0,
                             (verify.stdout or "")[-1500:] + (verify.stderr or "")[-1500:])
            self.assertTrue(report["ok"])
            self.assertEqual(report["ticks"], 40)
            self.assertEqual(report["errors"], [])
            self.assertTrue(report["checks"]["replay_reproduces_every_tick"])
            self.assertTrue(report["checks"]["frames_rerender_pixel_identical"])
            self.assertTrue(report["checks"]["csv_join_table_ok"])
            self.assertTrue(report["checks"]["two_distinct_clients"])
            self.assertEqual(
                {c["slot"]: c["name"] for c in report["network_clients"]},
                {1: "E2E-Alpha", 2: "E2E-Bravo"},
                "record_match must pin bot1 to slot 1 and bot2 to slot 2",
            )
            self.assertEqual(report["frames_rendered_and_matched"], report["frames"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
