import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.config import CLUBS
from prem.football import Invalid, opening
from prem.league import League, Scenario, standings
from prem.runner import commit, replay, run, scripted


class LeagueTests(unittest.TestCase):
    def test_calendar_and_ties(self):
        s = League()
        self.assertEqual(len(s.calendar), 38)
        self.assertEqual(
            {g for week in s.calendar for g in week},
            {(a, b) for a in CLUBS for b in CLUBS if a != b},
        )
        for week in s.calendar:
            self.assertCountEqual([c for game in week for c in game], CLUBS)
        self.assertEqual([r["rank"] for r in standings([])], [1] * 20)
        self.assertEqual([r["club"] for r in standings([])], sorted(CLUBS))

    def test_atomic_tools(self):
        s = League()
        other = League()
        obs = s.observe()
        plan = opening(obs)
        bad = obs["market"][-1]["id"]
        for attempt in [
            dict(plan, xi=plan["xi"][:-1]),
            dict(plan, sign=bad),
            dict(plan, week=True),
            dict(plan, bench=[{}]),
        ]:
            with self.assertRaises(Invalid):
                s.submit_matchweek(attempt)
            self.assertEqual(s.observe(), obs)
            self.assertEqual(s.signings, [])
        with self.assertRaises(Invalid):
            s.submit_touchline_action({})
        live = s.submit_matchweek(plan)
        self.assertIn(plan["sign"], s.squads["FUL"])
        self.assertEqual(other.observe(), obs)
        with self.assertRaises(Invalid):
            s.submit_matchweek(plan)
        self.assertEqual(s.observe(), live)
        s.current["seed"] = 999
        s.calendar[-1].reverse()
        self.assertEqual(s.observe(), live)
        live["xi"].clear()
        self.assertEqual(len(s.observe()["xi"]), live["counts"][0])

    def test_resume_and_full_season(self):
        with TemporaryDirectory() as root:
            sc = Scenario(injury=True, preset="thin", budget=80)
            pause = run(sc, root=root, limit=3)
            folder = Path(root) / pause["run"]
            first = replay(folder)
            self.assertIsNotNone(first.current)
            result = run(sc, root=root, resume=True)
            s = replay(folder)
            self.assertEqual(len(s.results), 380)
            self.assertEqual(sum(r["gd"] for r in result["table"]), 0)
            for row in result["table"]:
                self.assertEqual(row["p"], 38)
                self.assertEqual(row["pts"], row["w"] * 3 + row["d"])
            self.assertTrue(s.done)
            self.assertTrue(152 <= result["decisions"] <= 228)
            self.assertEqual(
                result["spend"],
                sum(p["fee"] for p in s.signings if p["club"] == s.club),
            )
            self.assertTrue(all(x["week"] in (1, 20) for x in s.signings))
            self.assertEqual(run(sc, root=Path(root) / "repeat"), result)
            for log in ("matches.jsonl", "decisions.jsonl"):
                self.assertEqual(
                    (folder / log).read_bytes(),
                    (Path(root) / "repeat" / pause["run"] / log).read_bytes(),
                )

    def test_windows_and_midseason(self):
        s = League(Scenario(injury=True))
        obs = s.observe()
        while s.week < 21:
            if not s.current:
                self.assertEqual(bool(obs["market"]), s.week in (1, 20))
                if s.week == 20:
                    self.assertTrue(any(n.get("training") for n in obs["news"]))
                if s.week == 2:
                    with self.assertRaises(Invalid):
                        s.submit_matchweek(dict(opening(obs), sign="FULT1-1"))
            obs = commit(s, obs, scripted(obs))
        self.assertTrue(obs["last_match"])

    def test_controls_and_validation(self):
        for key in (
            "depth",
            "control",
            "preset",
            "club",
            "budget",
            "seed",
            "injury",
            "noisy",
            "coaches",
        ):
            with self.assertRaises(Invalid):
                Scenario(**{key: "?"})
        for mode in ("prematch", "live"):
            s = League(Scenario(control=mode))
            self.assertFalse(s.observe()["market"])
        with TemporaryDirectory() as root:
            bad = run(
                Scenario(preset="smoke", control="prematch"),
                "human",
                lambda o, e: {},
                root,
            )
            self.assertFalse(bad["complete"])
            self.assertEqual((bad["invalid"], bad["decisions"]), (10, 0))

    def test_torn_journal(self):
        with TemporaryDirectory() as root:
            sc = Scenario(preset="smoke")
            pause = run(sc, root=root, limit=2)
            folder = Path(root) / pause["run"]
            with (folder / "decisions.jsonl").open("ab") as f:
                f.write(b'{"week":')
            self.assertTrue(run(sc, root=root, resume=True)["complete"])
            self.assertEqual((folder / "decisions.partial").read_bytes(), b'{"week":')
            self.assertTrue(replay(folder).done)
