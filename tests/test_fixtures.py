"""Offline checks of the published draw and one-club benchmark."""

import csv
import json
import sys
import unittest
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from prem import fixtures
from prem.__main__ import main
from prem.football import Invalid
from prem.league import DEVELOPMENT, HELD_OUT, League, Scenario
from prem.model import fake_client
from prem.notebook import DOCUMENT
from prem.rosters import CURRENT, SEASON
from prem.runner import ProviderFailure, encode, lines, read, replay, run
from prem.study import evaluate, paired
from prem.viewer import data
from tests.test_notebook import tool


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_published_rounds(self):
        calendar = fixtures.schedule()
        with fixtures.SOURCE.open() as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(CURRENT), 20)
        self.assertEqual(len(calendar), 38)
        self.assertEqual(len(rows), 380)
        for i, row in enumerate(rows):
            self.assertEqual(int(row["id"]), i + 1)
            self.assertEqual(int(row["week"]), i // 10 + 1)
        for games in calendar:
            self.assertEqual(len(games), 10)
            self.assertCountEqual([c for game in games for c in game], CURRENT.keys())
        self.assertCountEqual(
            [game for games in calendar for game in games], permutations(CURRENT, 2)
        )
        for week, home, away in (
            (1, "ARS", "COV"),
            (1, "HUL", "MUN"),
            (1, "FUL", "CHE"),
            (8, "LIV", "BHA"),
            (17, "HUL", "LIV"),
            (19, "MCI", "TOT"),
            (20, "FUL", "TOT"),
            (31, "CHE", "FUL"),
            (38, "MUN", "FUL"),
            (38, "SUN", "MCI"),
        ):
            self.assertIn((home, away), calendar[week - 1])
        for club in CURRENT:
            league = League(Scenario(roster=SEASON, club=club))
            self.assertEqual(league.calendar, calendar)
            for entry in league.remaining_fixtures():
                pair = (club, entry["opponent"])
                self.assertIn(
                    pair if entry["home"] else pair[::-1], calendar[entry["week"] - 1]
                )
        bad = self.root / "fixtures.csv"
        bad.write_bytes(fixtures.SOURCE.read_bytes().replace(b"FUL,CHE", b"CHE,FUL"))
        with (
            patch.object(fixtures, "SOURCE", bad),
            self.assertRaisesRegex(Invalid, "snapshot"),
        ):
            League(Scenario(roster=SEASON))

    def test_setup_including_generated_players_and_noisy_scouting(self):
        leagues = [
            League(Scenario(roster=SEASON, seed=i, noisy=True)) for i in DEVELOPMENT[:3]
        ]
        for league in leagues:
            self.assertEqual(league.calendar, fixtures.schedule())
            self.assertEqual(league.squads, leagues[0].squads)
            self.assertEqual(league.budgets, leagues[0].budgets)
            self.assertEqual(league.sc.coaches, leagues[0].sc.coaches)
        for week in range(1, 39):
            for league in leagues:
                league.week = week
            for league in leagues[1:]:
                self.assertEqual(league.observe(), leagues[0].observe())
                if week in (1, 20):
                    for club in CURRENT:
                        self.assertEqual(league.market(club), leagues[0].market(club))
        for league in leagues:
            for player in league.squads["FUL"].values():
                if player["role"] == "D":
                    player["out"] = 1
            league.cover("FUL")
            self.assertTrue(league.news)
            self.assertEqual(league.squads, leagues[0].squads)

    def test_three_fresh_trials_with_identical_plans(self):
        starts = []

        def client(body):
            self.assertNotIn("seed", encode(body))
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            window = obs.get("window", {})
            if obs.get("week") == 1 and window.get("stage") == "enter":
                results = state.get("notebook_results", [])
                if not results:
                    starts.append(state)
                    self.assertEqual(state["note"], "")
                    self.assertEqual(state["notebook_text"], "")
                    return tool("report", week=1)
                self.assertEqual(results[0]["length"], 0)
                self.assertIn("error", results[0])
                if len(results) == 1:
                    return tool("append", text="Season started")
            self.assertEqual(state["notebook_text"], "Season started")
            return fake_client(body)

        args = "prem evaluate --roster 2026-27 --club CHE --manager fake --trials dev --root".split()
        with (
            patch.object(sys, "argv", [*args, str(self.root)]),
            patch("prem.model.fake_client", client),
        ):
            main()
        report = read(self.root / "report.json")
        self.assertEqual(report["n"], 3)
        self.assertEqual(starts, [starts[0]] * 3)
        self.assertEqual([p["seed"] for p in report["pairs"]], [1, 2, 3])
        self.assertTrue(set(DEVELOPMENT).isdisjoint(HELD_OUT))
        calendar = fixtures.schedule()
        openers = set()
        plans = set()
        initial = League(Scenario(roster=SEASON, club="CHE")).observe()
        for pair in report["pairs"]:
            candidate = self.root / pair["candidate"]
            baseline = self.root / pair["baseline"]
            self.assertEqual((candidate / DOCUMENT).read_text(), "Season started")
            # The offline client mirrors adaptive, so every event must agree.
            self.assertEqual(
                (candidate / "matches.jsonl").read_bytes(),
                (baseline / "matches.jsonl").read_bytes(),
            )
            for path in (candidate, baseline):
                info = read(path / "manifest.json")
                self.assertEqual(info["calendar"], 2)
                self.assertEqual(info["fixtures_sha256"], fixtures.SHA256)
                self.assertEqual(
                    info["seed_policy"], dict(version=2, scope="match", setup_seed=1)
                )
                self.assertEqual(info["settings"]["seed"], pair["seed"])
                observed = [r["observation"] for r in lines(path / "decisions.jsonl")]
                self.assertEqual(observed[0], initial)
                decisions = [o for o in observed if o["phase"] == "prematch"]
                for i, (games, obs, week) in enumerate(
                    zip(calendar, decisions, lines(path / "matches.jsonl"), strict=True)
                ):
                    # The journal puts the managed game first in each round.
                    self.assertCountEqual(
                        [(g["home"], g["away"]) for g in week["games"]], games
                    )
                    self.assertEqual(
                        obs["remaining_fixtures"], initial["remaining_fixtures"][i:]
                    )
                    game = next(
                        g for g in week["games"] if "CHE" in (g["home"], g["away"])
                    )
                    self.assertEqual(obs["home"], game["home"] == "CHE")
                    self.assertEqual(
                        obs["opponent"], game["away"] if obs["home"] else game["home"]
                    )
                    if i == 0:
                        plans.add(encode(game["starting"]))
                        openers.add(encode(game["events"]))
        self.assertEqual(len(plans), 1)
        self.assertEqual(len(openers), 3)
        self.assertTrue(replay(candidate).done)

    def test_final_reflection_failure_keeps_score_but_stops_batch(self):
        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            if obs["phase"] == "full_time":
                raise ProviderFailure("offline reflection failure")
            if obs.get("week") == 38 and not state.get("notebook_results"):
                return tool("reflect")
            return fake_client(body)

        args = "prem evaluate --manager fake --roster 2026-27 --control prematch --trials dev --root".split()
        args.append(str(self.root))
        with (
            patch.object(sys, "argv", args),
            patch("prem.model.fake_client", client),
            self.assertRaises(SystemExit) as failed,
        ):
            main()
        self.assertEqual(failed.exception.code, 1)
        report = read(self.root / "report.json")
        self.assertEqual(report["completion"], 1 / 3)
        self.assertEqual(report["n"], 1)
        self.assertIsNone(report["mean"])
        self.assertIsNone(report["ci95"])
        first, *remaining = report["pairs"]
        self.assertEqual(first["record"]["p"], 38)
        self.assertTrue(first["eligible"])
        self.assertEqual(first["delta"], 0)
        self.assertIn("offline reflection failure", first["failure"])
        self.assertEqual(first["diagnostics"]["failure_type"], "provider")
        self.assertTrue(all(p["status"] == "not_started" for p in remaining))
        markdown = (self.root / "report.md").read_text()
        self.assertIn("1/3 pairs completed", markdown)
        self.assertIn("offline reflection failure", markdown)
        self.assertIn("Not started", markdown)
        self.assertTrue(replay(self.root / first["candidate"]).done)
        self.assertIsNone(data(self.root)["mean"])
        with self.assertRaisesRegex(Invalid, "not started"):
            data(self.root, 2)

        with (
            patch.object(sys, "argv", [*args, "--resume"]),
            patch("prem.model.fake_client", side_effect=fake_client) as resumed,
        ):
            main()
            self.assertEqual(resumed.call_count, 2 * 38)
        final = read(self.root / "report.json")
        self.assertEqual(final["pairs"][0], first)
        self.assertTrue(final["eligible"])
        self.assertEqual(final["n"], 3)
        self.assertEqual(final["mean"], 0)
        self.assertEqual(final["ci95"], [0, 0])

    def test_calendar_one_replays_separately(self):
        old = Scenario(roster=SEASON, preset="single", calendar=1)
        current = Scenario(roster=SEASON, preset="single")
        report = evaluate(self.root, [old], "strongest")
        pair = report["pairs"][0]
        legacy = replay(self.root / pair["candidate"])
        self.assertIn(("CHE", "FUL"), legacy.calendar[0])
        with self.assertRaisesRegex(Invalid, "calendar"):
            evaluate(self.root, [current], "strongest", resume=True)
        self.assertEqual(read(self.root / "report.json"), report)
        new = run(current, root=self.root)
        with self.assertRaisesRegex(Invalid, "Unpaired"):
            paired(self.root, [(pair["candidate"], new["run"])])
