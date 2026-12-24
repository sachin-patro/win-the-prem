"""Acceptance is measured per assigned decision, independent of the score."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

from harbor_prem.episode import create_server
from harbor_prem.verify import BadJournal, grade, verify
from prem.league import Scenario
from prem.runner import encode, read, run, scripted
from prem.study import paired


class EligibilityTests(unittest.TestCase):
    def test_scripted_mode_assigns_no_candidate_decisions(self):
        with TemporaryDirectory() as temp:
            sc = Scenario(control="scripted", preset="smoke")
            base = run(sc, root=temp)
            result = run(sc, "model", root=temp)
            self.assertEqual(result["attempts"], 0)
            self.assertIsNone(result["first_attempt_validity"])
            report = paired(temp, [(result["run"], base["run"])])
            self.assertIn("No decisions", report["pairs"][0]["exclusion"])

    def test_harbor_tenth_rejection_ends_episode_and_replays_unscored(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            settings = dict(
                scenario=dict(club="CHE", roster="2026-27", preset="smoke"),
                label="Empty",
            )
            with create_server(settings, source, ("127.0.0.1", 0)) as server:
                url = f"http://127.0.0.1:{server.server_port}/submit"
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    for turn in range(1, 11):
                        body = encode(
                            dict(turn=turn, action={}, calls=turn, cost=turn / 1000)
                        ).encode()
                        with urlopen(url, body, timeout=5) as response:
                            view = json.load(response)
                        self.assertEqual(view["done"], turn == 10)
                    self.assertFalse(view["completed"])
                    with self.assertRaises(HTTPError) as stale:
                        urlopen(
                            url, encode(dict(turn=11, action={})).encode(), timeout=5
                        )
                    stale.exception.close()
                    self.assertEqual(stale.exception.code, 409)
                finally:
                    server.shutdown()
                    thread.join()
            grade(settings, source, root)
            self.assertEqual(read(root / "reward.json"), {"completed": 0})
            study = root / "study"
            report = read(study / "report.json")
            self.assertIsNone(report["mean"])
            self.assertIsNone(report["pairs"][0]["delta"])
            self.assertFalse((study / "replay.html").exists())
            self.assertIn("10 attempts", (study / "report.md").read_text())
            candidate = report["pairs"][0]["candidate"]
            result = read(study / candidate / "result.json")
            self.assertEqual(result["failure_type"], "attempts_exhausted")
            self.assertEqual(result["cost"], 0.01)
            self.assertEqual(result["first_attempt_validity"], 0)
            self.assertEqual((source / candidate / "decisions.jsonl").read_bytes(), b"")
            with (source / "attempts.jsonl").open("a") as f:
                print(encode(dict(turn=11, action={})), file=f)
            with self.assertRaisesRegex(BadJournal, "extra actions"):
                verify(settings, source, root / "extra")

    def test_successful_corrections_count(self):
        with TemporaryDirectory() as temp:
            sc = Scenario()
            baseline = run(sc, root=temp)

            def correct(obs, error):
                return scripted(obs) if error else {}

            candidate = run(sc, "human", correct, temp)
            self.assertEqual(candidate["invalid"], candidate["decisions"])
            self.assertEqual(candidate["first_attempt_validity"], 0)
            result = paired(temp, [(candidate["run"], baseline["run"])])
            self.assertEqual(result["n"], 1)
            self.assertEqual(result["mean"], 0)
            self.assertIsNone(result["pairs"][0]["exclusion"])

    def test_empty_or_malformed_is_distinct_from_missing_evidence(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            settings = dict(scenario=dict(preset="smoke"), label="Test")
            with self.assertRaises(FileNotFoundError):
                grade(settings, root, root)
            self.assertFalse((root / "reward.json").exists())
            for index, raw in enumerate([b"", b"bad", b"\xff", b'{"turn":true}']):
                (root / "attempts.jsonl").write_bytes(raw)
                output = root / str(index)
                grade(settings, root, output)
                self.assertEqual(read(output / "reward.json"), {"completed": 0})
