import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.football import Invalid, opening
from prem.league import League, Scenario
from prem.match import advance, drain, fixture, side, skill
from prem.rosters import CURRENT, SEASON, SPEED, squads
from prem.runner import read, replay, run


class RosterTests(unittest.TestCase):
    def test_frozen_squads(self):
        teams = squads("CHE", None)
        self.assertEqual(len(teams), 20)
        ids = [pid for squad in teams.values() for pid in squad]
        self.assertEqual(len(ids), 580)
        self.assertEqual(len(set(ids)), 580)
        self.assertEqual(teams["CHE"]["P244851"]["name"], "Cole Palmer")
        self.assertEqual(teams["MUN"]["P141746"]["name"], "Bruno Fernandes")
        self.assertEqual(teams["MUN"]["P446008"]["peak_kmh"], 35.94)
        self.assertEqual(
            {
                int(i[1:])
                for team in teams.values()
                for i, p in team.items()
                if "peak_kmh" in p
            },
            SPEED.keys(),
        )
        for squad in teams.values():
            for p in squad.values():
                self.assertTrue(all(20 <= v <= 99 for v in p["attributes"].values()))

    def test_all_shapes_fit_thin(self):
        for club in CURRENT:
            pool = squads(club, 16)[club]
            self.assertEqual(len(pool), 16)
            self.assertTrue(
                Counter(p["role"] for p in pool.values()) >= Counter(G=1, D=4, M=5, F=3)
            )
        with self.assertRaises(Invalid):
            Scenario(club="WHU", roster=SEASON)
        with self.assertRaises(Invalid):
            Scenario(club="COV")
        with self.assertRaises(Invalid):
            League(Scenario(club="CHE", roster=SEASON, depth=33))

    def test_public_profiles(self):
        s = League(Scenario(club="CHE", roster=SEASON))
        o = s.observe()
        by_id = {p["id"]: p for p in o["squad"]}
        live = s.submit_matchweek(opening(o))
        for p in live["xi"] + live["bench"]:
            if p["id"] in by_id:
                self.assertEqual(p["attributes"], by_id[p["id"]]["attributes"])
                self.assertEqual(p["name"], by_id[p["id"]]["name"])
            else:
                self.assertTrue(p["generated"])
        before = s.observe()
        live["xi"][0]["attributes"].clear()
        self.assertEqual(before, s.observe())

    def test_match_effects(self):
        s = League(Scenario(club="CHE", roster=SEASON, control="live"))

        def team(c):
            p = opening(
                dict(s.preview(c), market=[]),
                coach=("4-3-3", "balanced", "wide", "balanced", False),
            )
            return side(c, s.squads[c], p)

        m = fixture(1, "pace-test", team("CHE"), team("MUN"))
        for p in m["sides"][0]["players"].values():
            p["attributes"]["stamina"] = 95
            p["attributes"]["pace"] = 99
        slower = deepcopy(m)
        for p in slower["sides"][0]["players"].values():
            p["attributes"]["pace"] = 20
        advance(m)
        advance(slower)
        self.assertNotEqual(m["events"], slower["events"])
        a, b = deepcopy(m), deepcopy(m)
        i = a["sides"][0]["xi"][1]
        tired = b["sides"][0]["players"][i]
        tired["attributes"]["stamina"] = 30
        drain(a, 0)
        drain(b, 0)
        self.assertGreater(a["sides"][0]["players"][i]["fit"], tired["fit"])
        self.assertNotEqual(skill(tired, "finishing"), skill(tired, "defending"))

    def test_current_season_replay(self):
        with TemporaryDirectory() as root:
            sc = Scenario(club="MUN", roster=SEASON)
            result = run(sc, root=root)
            path = Path(root) / result["run"]
            league = replay(path)
            self.assertEqual({r["club"] for r in result["table"]}, CURRENT.keys())
            self.assertEqual(len(league.results), 380)
            self.assertIn("roster_data", read(path / "manifest.json"))
