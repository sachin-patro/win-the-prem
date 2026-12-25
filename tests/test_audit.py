"""Development audit, season evidence and fixed live choices, entirely offline."""

import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from prem.audit import CLUBS, POLICIES, choose, protocol, summarize
from prem.football import hold
from prem.league import League, Scenario
from prem.match import observe
from prem.runner import lines, read
from prem.scenarios import SIGNALS, branch, load

RESULTS = Path(__file__).resolve().parents[1] / "results"


class AuditTests(unittest.TestCase):
    def cli(self, module, *args):
        p = subprocess.run(
            [sys.executable, "-m", module, *args],
            text=True,
            capture_output=True,
            timeout=150,
        )
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)

    def test_audit_cli_matches_full_season_replay_and_incidents(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "audit.json"
            self.cli("prem.audit", "--seeds", "1", "--workers", "2", "--output", output)
            study = read(output)
            rows = study["rows"]
            self.assertEqual(
                [(r["seed"], r["club"]) for r in rows], [(1, c) for c in CLUBS]
            )
            for r in rows:
                self.assertEqual(set(r["points"]), set(POLICIES))
            frozen = read(RESULTS / "validation.json")
            self.assertEqual(study["protocol"], frozen["protocol"])
            self.assertEqual(study["example_scenario"], frozen["example_scenario"])
            self.assertEqual(rows, [r for r in frozen["rows"] if r["seed"] == 1])
            self.assertTrue(all(r["same_events"] for r in rows))
            summary = study["summary"]
            self.assertEqual(summary["pairs"], len(CLUBS))
            self.assertIsNone(summary["contrasts"]["adaptive_minus_hold"]["ci95"])
            self.assertEqual(summary["league"]["fixtures"], 380)
            self.assertEqual(
                summary["different_openers"],
                sum(r["opener"] != r["reversed_xi"] for r in rows),
            )

            def points(score):
                return 3 if score[0] > score[1] else int(score[0] == score[1])

            self.assertEqual(
                summary["different_outcomes"],
                sum(points(r["opener"]) != points(r["reversed_xi"]) for r in rows),
            )

            # Independently compare the audit with both managers' recorded seasons.
            self.cli(
                "prem",
                "evaluate",
                "--club",
                "FUL",
                "--seed",
                "1",
                "--roster",
                "2026-27",
                "--manager",
                "strongest",
                "--root",
                root,
            )
            pair = read(root / "report.json")["pairs"][0]
            ful = next(r for r in rows if r["club"] == "FUL")
            for key, policy in (("baseline", "adaptive"), ("candidate", "strongest")):
                folder = root / pair[key]
                self.cli("prem", "replay", folder)
                self.assertEqual(
                    read(folder / "result.json")["record"]["pts"], ful["points"][policy]
                )
            self.assertEqual(
                pair["delta"], ful["points"]["strongest"] - ful["points"]["adaptive"]
            )
            games = [
                game
                for w in lines(root / pair["baseline"] / "matches.jsonl")
                for game in w["games"]
            ]
            cards = Counter(
                e["second"] for g in games for e in g["events"] if e["kind"] == "red"
            )
            # A fixed development season must include both causes and catch a
            # return to the original ~190 dismissals per 380 matches.
            self.assertGreater(cards[True], 0)
            self.assertGreater(cards[False], 0)
            self.assertLess(sum(cards.values()), 100)
            for game in games:
                booked = set()
                for event in game["events"]:
                    if event["kind"] == "yellow":
                        booked.add(event["player"])
                    elif event["kind"] == "red" and event["second"]:
                        self.assertIn(event["player"], booked)
            self.assertEqual(summary["league"]["second_yellow"], cards[True])
            self.assertEqual(summary["league"]["straight_red"], cards[False])
            self.assertEqual(
                summary["league"]["goals"], sum(sum(g["score"]) for g in games)
            )

    def test_selection_extremes_preserve_ratings_and_match_tactics(self):
        league = League(Scenario(club="CHE", roster="2026-27"))
        obs = league.observe()
        strong, weak = [choose(obs, p) for p in ("strongest", "weakest")]
        self.assertEqual(obs, league.observe())
        for plan in (weak, strong):
            league.validate_plan("CHE", plan)
        for key in strong.keys() - {"xi", "bench"}:
            self.assertEqual(strong[key], weak[key])
        ratings = {p["id"]: p["rating"] for p in obs["squad"]}
        self.assertGreater(
            sum(map(ratings.get, strong["xi"])), sum(map(ratings.get, weak["xi"]))
        )

    def test_published_statistics(self):
        for name in ("quality", "discipline", "validation"):
            data = read(RESULTS / (name + ".json"))
            self.assertEqual(summarize(data["rows"]), data["summary"])

    def test_development_contract_and_order_invariance(self):
        from prem.league import DEVELOPMENT, HELD_OUT

        data = read(RESULTS / "validation.json")
        self.assertEqual(data["protocol"], protocol())
        self.assertEqual(
            [(r["seed"], r["club"]) for r in data["rows"]],
            [(s, c) for s in DEVELOPMENT for c in CLUBS],
        )
        self.assertTrue(set(DEVELOPMENT).isdisjoint(HELD_OUT))
        self.assertTrue(all(r["same_events"] for r in data["rows"]))
        self.assertEqual(data["summary"]["different_openers"], 0)
        self.assertEqual(data["summary"]["different_outcomes"], 0)
        self.assertEqual(data["summary"]["league"]["fixtures"], 3800)

    def test_replay_recorded_model_actions_against_holding(self):
        record = read(RESULTS / "quality-actions.json")
        self.assertEqual(record["scenarios"].keys(), SIGNALS.keys())
        for case, data in record["scenarios"].items():
            snapshot = load(case, engine="1.0")
            obs = observe(snapshot)
            self.assertEqual(data["signal"], SIGNALS[case])
            for side, choice in enumerate((data["action"], hold(obs))):
                games = [
                    branch(snapshot, choice, seed)
                    for seed in range(record["continuations"])
                ]
                for metric, field in (("points", "points"), ("signal", SIGNALS[case])):
                    self.assertEqual(
                        mean(g[field] for g in games), data["means"][metric][side]
                    )
            self.assertEqual(observe(snapshot), obs)
