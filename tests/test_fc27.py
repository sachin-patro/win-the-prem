"""Paired first halves isolate skills from selection and live tactical changes."""

import unittest
from collections import Counter
from copy import deepcopy
from statistics import mean

from prem import fc27
from prem.football import opening
from prem.league import League, Scenario
from prem.match import advance, fixture, possession, score, side, stats
from prem.rosters import SEASON

CASES = [
    ("F", "pace", "wide", "shots"),
    ("F", "acceleration", "wide", "shots"),
    ("F", "strength", "direct", "shots"),
    ("F", "dribbling", "wide", "shots"),
    ("M", "passing", "central", "possessions"),
    ("M", "vision", "central", "shots"),
    ("F", "positioning", "central", "shots"),
    ("F", "finishing", "central", "xg"),
    ("F", "composure", "central", "xg"),
    ("D", "defending", "central", "against"),
    ("M", "stamina", "central", "fitness"),
    ("G", "kicking", "direct", "shots"),
    ("G", "handling", "central", "against"),
    ("G", "positioning", "central", "against"),
    ("G", "diving", "central", "against"),
    ("G", "reflexes", "central", "against"),
]


def lineup(league, c, route):
    plan = opening(
        dict(league.preview(c), market=[]),
        coach=("4-3-3", "high", route, "balanced", False),
    )
    return side(c, league.squads[c], plan, engine=league.engine)


def sweep(league, case, seeds=32):
    role, attribute, route, metric = case
    home = lineup(league, "CHE", route)
    away = lineup(league, "MUN", "central")
    ids = [i for i in home["xi"] if home["players"][i]["role"] == role]

    def play(seed, value):
        m = fixture(seed, "paired-skills", deepcopy(home), deepcopy(away))
        players = m["sides"][0]["players"]
        for i in ids:
            players[i]["attributes"][attribute] = value
        previous = None
        for minute in range(1, 46):
            m["minute"] = minute
            previous = possession(m, previous)
        if metric == "fitness":
            return mean(players[i]["fit"] for i in ids)
        if metric == "against":
            return stats(m["events"], 1)["xg"]
        return stats(m["events"], 0)[metric]

    return tuple(mean(play(seed, value) for seed in range(seeds)) for value in (55, 85))


class RatingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.league = League(Scenario(club="CHE", roster=SEASON))

    def test_ratings_and_fallback(self):
        teams = self.league.squads
        sources = Counter(
            p["rating_source"] for team in teams.values() for p in team.values()
        )
        self.assertEqual(sources, {"FC27": 544, "estimated": 36})
        palmer = teams["CHE"]["P244851"]
        self.assertEqual(palmer["rating"], 85)
        self.assertEqual(palmer["attributes"]["finishing"], 82)
        self.assertEqual(palmer["attributes"]["strength"], 60)
        self.assertEqual(palmer["attributes"]["pace"], 75)
        self.assertEqual(teams["CHE"]["P98980"]["attributes"]["reflexes"], 85)
        self.assertEqual(teams["CHE"]["P616109"]["rating_source"], "estimated")
        self.assertEqual(teams["AVL"]["P119090"]["rating"], 82)
        self.assertEqual(teams["NFO"]["P204822"]["rating"], 71)
        self.assertEqual(len(fc27.load()), 544)

    def test_same_draw_can_change_the_score(self):
        # A selected illustrative seed. The sweep below measures average effects.
        original = League(Scenario(club="CHE", roster=SEASON), engine="1.0")
        real = fixture(
            241,
            "paired-skills",
            lineup(original, "CHE", "central"),
            lineup(original, "MUN", "central"),
            engine="1.0",  # Reproduce the published historical example.
        )
        old = deepcopy(real)
        old["sides"][0]["players"]["P244851"]["attributes"]["finishing"] = 64
        for game in (old, real):
            advance(game)
            self.assertEqual(game["minute"], 31)

        def chance(game):
            return next(
                e for e in game["events"] if e["minute"] == 22 and e["kind"] == "shot"
            )

        miss, goal = chance(old), chance(real)
        self.assertEqual(miss["player"], "P244851")
        self.assertEqual(dict(miss, xg=0.105, outcome="goal"), goal)
        self.assertEqual((miss["xg"], miss["outcome"]), (0.092, "miss"))
        self.assertEqual((score(old), score(real)), ([0, 0], [1, 0]))

    def test_attribute_directions(self):
        self.assertEqual(
            {key for role, key, *_ in CASES if role != "G"},
            set(fc27.OUTFIELD) | {"stamina"},
        )
        self.assertEqual(
            {key for role, key, *_ in CASES if role == "G"}, set(fc27.KEEPERS)
        )
        for case in CASES:
            with self.subTest(case=case):
                low, high = sweep(self.league, case)
                if case[-1] == "against":
                    self.assertLess(high, low)
                else:
                    self.assertGreater(high, low)


if __name__ == "__main__":
    league = League(Scenario(club="CHE", roster=SEASON))
    for case in CASES:
        low, high = sweep(league, case, seeds=100)
        print(*case, f"{low:.3f} → {high:.3f}", flush=True)
