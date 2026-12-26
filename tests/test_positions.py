"""Position data, legal assignments and full-match permutation checks."""

import unittest
from copy import deepcopy

from prem.fc27 import load_positions
from prem.football import Invalid, hold, opening
from prem.league import League, Scenario
from prem.match import skill
from prem.numbers import SquadNumbers
from prem.positions import LAYOUTS, assign, penalty


class PositionTests(unittest.TestCase):
    def test_roster_and_fit(self):
        profiles = load_positions()
        self.assertEqual(len(profiles), 544)
        self.assertEqual(sum(len(p) > 1 for p in profiles.values()), 357)
        self.assertEqual(profiles["225796"], ["RB", "CDM", "CM"])
        league = League(Scenario(club="CHE", roster="2026-27"))
        squad = league.squads["CHE"]
        self.assertEqual(
            sum(
                not p["positions"]
                for pool in league.squads.values()
                for p in pool.values()
            ),
            36,
        )
        james = squad["P225796"]
        self.assertEqual(
            [penalty(james, slot) for slot in ("RB", "LCM", "ST")], [0, 1, 5]
        )
        self.assertEqual(penalty({"role": "D"}, "LB"), 0)
        self.assertEqual(penalty({"role": "D"}, "ST"), 5)
        self.assertIn("positions_sha256", league.sc.manifest()["roster_data"])
        self.assertNotIn(
            "positions_sha256", league.sc.manifest(engine="1.1")["roster_data"]
        )

    def test_named_assignments_change_live_skill_without_mutating_ratings(self):
        league = League(Scenario(club="CHE", roster="2026-27"))
        plan = opening(league.observe())
        original = deepcopy(league.squads["CHE"]["P225796"])
        live = league.submit_matchweek(dict(plan, slots={"LB": "P225796"}))
        james = next(p for p in live["xi"] if p["id"] == "P225796")
        self.assertEqual((james["slot"], james["position_penalty"]), ("LB", 5))
        self.assertEqual(skill(james), skill(dict(james, position_penalty=0)) - 5)
        james["positions"].clear()
        self.assertEqual(league.squads["CHE"]["P225796"], original)
        self.assertEqual(
            next(p for p in league.observe()["xi"] if p["id"] == "P225796")[
                "positions"
            ],
            original["positions"],
        )

    def test_all_shapes_and_invalid_assignments(self):
        league = League(Scenario(club="CHE", roster="2026-27"))
        o = league.observe()
        for shape, layout in LAYOUTS.items():
            a = opening(
                dict(o, market=[]), coach=(shape, "balanced", "direct", "left", False)
            )
            players = league.squads["CHE"]
            expected = assign(shape, a["xi"], players, {})
            self.assertEqual(list(expected), layout)
            self.assertEqual(expected, assign(shape, a["xi"][::-1], players, {}))
            for bad in (
                None,
                ["G"],
                {"XX": a["xi"][1]},
                {"GK": a["xi"][2]},
                {"RB": a["xi"][0]},
                {"RB": a["bench"][0]},
                {"LB": a["xi"][1], "RB": a["xi"][1]},
            ):
                with self.assertRaises(Invalid):
                    league.submit_matchweek(dict(a, slots=bad))
                self.assertEqual(o, league.observe())

    def test_engine_replays_old_order_but_new_matches_are_identical(self):
        def play(engine, reverse):
            league = League(
                Scenario(
                    seed=9, club="CHE", roster="2026-27", preset="single", calendar=1
                ),
                engine=engine,
            )
            a = opening(league.observe(), strongest=True)
            if reverse:
                a["xi"][-2:] = a["xi"][-2:][::-1]
            o = league.submit_matchweek(a)
            while not league.done:
                o = league.submit_touchline_action(hold(o))
            return league.last_week["games"][0]

        self.assertEqual(play("1.0", False)["score"], [2, 2])
        self.assertEqual(play("1.0", True)["score"], [3, 2])
        self.assertEqual(play("1.2", False), play("1.2", True))

    def test_outfield_swap_and_rejection_at_live_stop(self):
        league = League(Scenario(club="CHE", roster="2026-27"))
        numbers = SquadNumbers()
        plan = opening(numbers.observe(league.observe()))
        live = league.submit_matchweek(numbers.decode(plan))
        view = numbers.observe(live)
        by_slot = {p["slot"]: p["id"] for p in view["xi"]}
        for bad in ({"RB": "2"}, {"LB": view["bench"][0]["id"]}, {"LW": "3"}):
            with self.assertRaises(Invalid):
                league.submit_touchline_action(
                    numbers.decode(dict(stop=view["stop"], slots=bad))
                )
            self.assertEqual(league.observe(), live)
        change = dict(
            stop=view["stop"], slots={"RB": by_slot["RM"], "RM": by_slot["RB"]}
        )
        after = numbers.observe(league.submit_touchline_action(numbers.decode(change)))
        self.assertEqual(
            next(p["role"] for p in after["xi"] if p["id"] == by_slot["RM"]), "D"
        )
        self.assertEqual(after["subs"], view["subs"])
