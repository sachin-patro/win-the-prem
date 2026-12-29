"""The yardstick's decisions, and its separation from the rival clubs."""

import unittest
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from prem import runner
from prem.config import COACHES, TACTICS
from prem.football import Invalid
from prem.league import League, Scenario
from prem.reference import reference
from prem.study import check_protocol, evaluate, paired


def person(i, role="M", rating=75, fit=100):
    return dict(id=i, role=role, rating=rating, fit=fit, yellow=False)


def stop(minute=60, score=(0, 0), **changes):
    obs = dict(
        phase="touchline",
        stop=f"x@{minute}",
        minute=minute,
        score=list(score),
        plan=dict(press="low"),
        subs=5,
        windows=3,
        forced=[],
        xi=[person("g", "G", 80, 60), person("a", fit=60), person("b")],
        bench=[person("k", "G", 85), person("m", rating=72), person("f", "F", 90)],
    )
    return dict(obs, **changes)


class ReferenceTests(unittest.TestCase):
    def test_press_switches_at_75_regardless_of_score(self):
        for score in ((1, 0), (1, 1), (0, 1)):
            with self.subTest(score=score):
                for minute in (45, 60, 74):
                    self.assertEqual(
                        reference(stop(minute, score, bench=[])),
                        dict(stop=f"x@{minute}", hold=True),
                    )
                self.assertEqual(
                    reference(stop(75, score, bench=[])),
                    dict(stop="x@75", press="high"),
                )
                late = stop(84, score, bench=[], plan=dict(press="high"))
                self.assertEqual(reference(late), dict(stop="x@84", hold=True))

    def test_press_change_can_coincide_with_substitutions(self):
        self.assertEqual(
            reference(stop(75)), dict(stop="x@75", press="high", subs=[["a", "m"]])
        )

    def test_substitutions(self):
        hold = dict(stop="x@60", hold=True)
        # The tired midfielder goes off. Keepers and other roles stay put.
        self.assertEqual(reference(stop())["subs"], [["a", "m"]])
        self.assertIn("hold", reference(stop(45)))
        self.assertEqual(reference(stop(windows=0)), hold)
        self.assertEqual(reference(stop(subs=0)), hold)
        self.assertEqual(reference(stop(bench=[person("m", rating=50)])), hold)
        # An injured keeper is replaced at once, and before any tired player.
        hurt = [person("h", "G")]
        self.assertEqual(reference(stop(20, forced=hurt))["subs"], [["h", "k"]])
        one = stop(forced=[person("h")], subs=1)
        self.assertEqual(reference(one)["subs"], [["h", "m"]])

    def test_rivals_keep_their_own_coaches(self):
        league = League(Scenario(club="FUL", roster="2026-27"))
        obs = league.observe()
        while league.week == 1:
            obs = runner.commit(league, obs, reference(obs))
        plans = {}
        for game in league.last_week["games"]:
            for side, start in zip(("home", "away"), game["starting"], strict=True):
                plans[game[side]] = start["plan"]
        plan = plans.pop("FUL")
        self.assertEqual((plan["formation"], plan["press"]), ("4-5-1", "low"))
        keys = ("formation", *TACTICS)
        for club, plan in plans.items():
            style = COACHES[league.sc.coaches[club]]
            self.assertEqual(plan, dict(zip(keys, style, strict=True)))

    def test_versions_are_never_mixed(self):
        sc = Scenario(preset="smoke")
        self.assertEqual(runner.manifest(sc, "adaptive", {})["reference"], 4)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = partial(runner.manifest, reference=None)
            with patch("prem.runner.manifest", old), patch("prem.study.manifest", old):
                names = [runner.run(sc, m, root=root)["run"] for m in self.managers]
            self.assertNotIn(
                "reference", runner.read(root / names[0] / "manifest.json")
            )
            for name in names:
                self.assertTrue(runner.replay(root / name).done)
            with self.assertRaises(Invalid):
                paired(root, [names])
            evaluate(root / "new", [sc], "strongest")
            with patch("prem.study.REFERENCE", 99), self.assertRaises(Invalid) as e:
                check_protocol(root / "new")
            self.assertIn("Different reference manager", str(e.exception))

    managers = ("strongest", "adaptive")


if __name__ == "__main__":
    unittest.main()
