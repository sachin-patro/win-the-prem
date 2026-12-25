import unittest
from copy import deepcopy

from prem.football import Invalid, hold, touchline
from prem.match import advance, card, observe, score, stops
from prem.scenarios import branch, friendly, load


class MatchTests(unittest.TestCase):
    def reject(self, m, action):
        before = deepcopy(m)
        with self.assertRaises(Invalid):
            advance(m, action)
        self.assertEqual(m, before)

    def test_dismissal_cause_and_repeat_booking_risk(self):
        for high in (True, False):
            self.assertEqual(card(0.0001, True, high), ("red", False))
            self.assertEqual(card(0.0001, False, high), ("red", False))
            self.assertEqual(card(0.003, True, high), ("red", True))
            self.assertEqual(card(0.02, False, high), ("yellow", False))
            self.assertIsNone(card(0.02, True, high))
            self.assertEqual(card(0.02, True, high, "1.0"), ("red", True))
        self.assertIsNone(card(0.007, True, False))
        self.assertEqual(card(0.007, True, True), ("red", True))

    def test_reactions(self):
        m = load("chase")
        o = observe(m)
        self.assertIn("injury", o["reasons"])
        self.assertEqual(o["counts"][0], 9)
        a = touchline(o)
        self.assertEqual(a["subs"][0][0], o["forced"][0]["id"])
        self.reject(m, dict(a, subs=a["subs"] * 2))
        advance(m, a)
        self.assertIn(a["subs"][0][1], m["sides"][0]["xi"])
        self.reject(m, a)

    def test_red_and_windows(self):
        m = load("protect")
        o = observe(m)
        red = next(
            e["player"] for e in m["events"] if e["kind"] == "red" and e["team"] == 0
        )
        self.assertEqual(o["counts"], [10, 11])
        s = m["sides"][0]
        self.reject(m, dict(stop=o["stop"], subs=[[red, s["bench"][0]]]))
        s["windows"] = 0
        self.reject(m, dict(stop=o["stop"], subs=[[s["xi"][0], s["bench"][0]]]))
        m = load("press")
        s = m["sides"][0]
        advance(
            m,
            dict(
                stop=observe(m)["stop"],
                subs=[[s["xi"][0], s["bench"][0]], [s["xi"][1], s["bench"][1]]],
            ),
        )
        self.assertEqual((s["subs"], s["windows"]), (3, 3))

    def test_schedule_and_caps(self):
        for seed in range(30):
            m = advance(friendly(seed))
            minutes = []
            while m["minute"] < 90:
                minutes.append(m["minute"])
                advance(m, touchline(observe(m)))
            self.assertTrue({45, 60, 75} <= set(minutes))
            self.assertLessEqual(len(minutes), 5)
            self.assertEqual(minutes, sorted(set(minutes)))

    def test_emergency(self):
        m = friendly(1)
        m["minute"] = 78
        s = m["sides"][0]
        s["extra"] = 0
        s["forced"] = [s["xi"].pop()]
        stops(m, score(m), [])
        self.assertEqual(m["events"][-1]["kind"], "emergency")
        self.assertEqual((s["windows"], len(s["xi"])), (2, 11))

    def test_branches(self):
        m = load("protect")
        o = observe(m)
        self.assertEqual((o["score"], o["minute"]), ([1, 0], 75))
        a = branch(m, touchline(o), 42)
        b = branch(m, hold(o), 42)
        self.assertEqual(a, branch(m, touchline(o), 42))
        self.assertEqual(
            a["events"][: len(m["events"])], b["events"][: len(m["events"])]
        )
        self.assertNotEqual(a["events"][-10:], b["events"][-10:])
        m = load("press")
        o = observe(m)

        def losses(action):
            return sum(branch(m, action, i)["own_third_losses"] for i in range(40))

        self.assertLess(losses(touchline(o)), losses(hold(o)))

    def test_merged_goal_and_red(self):
        m = friendly(1)
        m["minute"] = 75
        m["events"] = [
            dict(team=0, kind="shot", outcome="goal"),
            dict(team=1, kind="red"),
        ]
        stops(m, [0, 0], m["events"])
        self.assertEqual(m["waiting"]["0"], ["scheduled", "red", "late_goal"])
        self.assertEqual(m["sides"][0]["extra"], 2)

    def test_detached_actions_and_observation(self):
        m = load("chase")
        saved = deepcopy(m)
        o = observe(m)
        o["reasons"].clear()
        o["timeline"][-1].clear()
        self.assertEqual(m, saved)
        a = touchline(observe(m))
        advance(m, a)
        saved = deepcopy(m)
        a["subs"].clear()
        self.assertEqual(m, saved)
