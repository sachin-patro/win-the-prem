"""Acceptance is measured per assigned decision, independent of the score."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from harbor_prem.protocol import Manager
from harbor_prem.verify import grade
from prem.league import Scenario
from prem.runner import encode, read, run, scripted
from prem.study import decision_coverage, paired


class EligibilityTests(unittest.TestCase):
    def test_boundary_and_delegation(self):
        result = dict(record={"p": 38}, decisions=180, fallbacks=9)
        self.assertTrue(decision_coverage(result, "full")["passed"])
        self.assertFalse(decision_coverage(result, "prematch")["passed"])
        self.assertFalse(decision_coverage(result, "scripted")["passed"])
        result["fallbacks"] += 1
        self.assertFalse(decision_coverage(result, "live")["passed"])
        result["fallbacks"] = 1
        self.assertTrue(decision_coverage(result, "prematch")["passed"])

    def test_empty_actions_never_score(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            sc = Scenario(club="CHE", roster="2026-27")
            settings = dict(scenario=sc.manifest()["settings"], label="Empty")

            def empty(view):
                packet = dict(turn=view["turn"], action={}, calls=0)
                with (source / "attempts.jsonl").open("a") as f:
                    print(encode(packet), file=f)
                return packet

            candidate = run(sc, "model", Manager("Empty", empty), source)
            self.assertEqual(candidate["fallbacks"], candidate["decisions"])
            self.assertEqual(candidate["invalid"], 2 * candidate["decisions"])
            grade(settings, source, root)
            self.assertEqual(read(root / "reward.json"), {"completed": 0})
            study = root / "study"
            report = read(study / "report.json")
            self.assertEqual(report["n"], 0)
            self.assertIsNone(report["mean"])
            self.assertIsNone(report["ci95"])
            self.assertIsNone(report["pairs"][0]["delta"])
            self.assertIn("95%", report["pairs"][0]["exclusion"])
            self.assertIn("Ineligible", (study / "report.md").read_text())
            self.assertTrue((study / "replay.html").is_file())

    def test_successful_corrections_count(self):
        with TemporaryDirectory() as temp:
            sc = Scenario()
            baseline = run(sc, root=temp)

            def correct(obs, error):
                return scripted(obs) if error else {}

            candidate = run(sc, "human", correct, temp)
            self.assertEqual(candidate["invalid"], candidate["decisions"])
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
