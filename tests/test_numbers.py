"""Managers choose squad numbers, while replay and the engine retain player IDs."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.football import Invalid
from prem.league import League, Scenario
from prem.model import Model, fake_client
from prem.numbers import SquadNumbers
from prem.runner import decide, lines, replay, run, scripted
from prem.viewer import season


class NumberTests(unittest.TestCase):
    def test_market_callup_and_subs(self):
        obs = League(Scenario(club="CHE", roster="2026-27")).observe()
        codes = SquadNumbers()
        view = codes.observe(obs)
        self.assertEqual([p["id"] for p in view["squad"]], list(map(str, range(1, 30))))
        self.assertEqual(view["squad"][2]["name"], "Cole Palmer")
        self.assertEqual(obs["squad"][2]["id"], "P244851")
        offer = obs["market"][-1]
        self.assertEqual(codes.decode({"sign": 35}), {"sign": offer["id"]})
        next_week = codes.observe(
            dict(
                squad=[offer, *reversed(obs["squad"]), {"id": "CHEY30"}],
                news=[{"injury": "P244851"}, {"callup": "CHEY30"}],
                last_match={"timeline": [{"player": "P244851"}, {"player": "P20001"}]},
            )
        )
        self.assertEqual(next_week["squad"][0]["id"], "35")
        self.assertEqual(next_week["news"], [{"injury": "3"}, {"callup": "36"}])
        self.assertEqual(
            next_week["last_match"]["timeline"], [{"player": "3"}, {"player": "opp1"}]
        )
        stop = "01-CHE-FUL@60"
        self.assertEqual(
            codes.decode(dict(stop=stop, subs=[[3, "35"]])),
            dict(stop=stop, subs=[["P244851", offer["id"]]]),
        )
        for bad in (True, 3.0, "P244851", "99", None, "opp1"):
            with self.subTest(value=bad), self.assertRaises(Invalid):
                codes.decode(dict(xi=[bad]))

    def test_duplicate_numbers_need_correction(self):
        league = League(Scenario(club="CHE", roster="2026-27"))
        obs = league.observe()
        seen = []

        def manager(view, error):
            seen.append(view)
            plan = scripted(view)
            if not error:
                plan["xi"][1] = int(plan["xi"][0])
            return plan

        errors = []
        result, _ = decide(
            obs, manager, league.submit_matchweek, SquadNumbers(), errors=errors
        )
        self.assertIn("distinct", errors[0]["error"])
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(result, scripted(obs))

    def test_kickoff_retry_explains_the_role_mismatch_in_public_numbers(self):
        league = League(Scenario(club="CHE", roster="2026-27", control="prematch"))
        original = league.observe()
        calls = []

        def manager(view, correction):
            calls.append(correction)
            self.assertEqual(league.observe(), original)
            plan = scripted(view)
            if not correction:
                plan["formation"] = "4-4-2" if plan["formation"] != "4-4-2" else "4-3-3"
            return plan

        decide(original, manager, league.submit_matchweek, SquadNumbers())
        self.assertEqual(len(calls), 2)
        retry = calls[-1]
        self.assertIn("Selected 1 G", retry["error"])
        self.assertIn("requires 1 G", retry["error"])
        self.assertTrue(all(i.isdigit() for i in retry["previous_action"]["xi"]))
        self.assertNotRegex(json.dumps(retry), r"P[0-9]{4,}")

    def test_unavailable_starter_and_reserve_are_named(self):
        league = League(Scenario(club="CHE", roster="2026-27"))
        squad = league.squads["CHE"]
        for p in squad.values():
            if p["name"] in ("Reece James", "Cole Palmer"):
                p["out"] = 1
        errors = []

        def manager(view, correction):
            plan = scripted(view)
            if not correction:
                plan["xi"][1] = 4
                plan["bench"][0] = "3"
            return plan

        decide(
            league.observe(),
            manager,
            league.submit_matchweek,
            SquadNumbers(),
            errors=errors,
        )
        self.assertEqual(len(errors), 1)
        self.assertIn("xi #4 Reece James (out=1)", errors[0]["error"])
        self.assertIn("bench #3 Cole Palmer (out=1)", errors[0]["error"])

    def test_resumed_prompts_and_replay(self):
        sc = Scenario(club="CHE", roster="2026-27", preset="smoke")

        def play(folder, pause):
            sent = []

            def client(body):
                text = body["messages"][-1]["content"]
                self.assertNotRegex(text, r"P\d{4,}|CHET1-")
                sent.append(json.loads(text)["observation"])
                return fake_client(body)

            if pause:
                run(sc, "model", Model(client=client), folder, limit=2)
            result = run(sc, "model", Model(client=client), folder, resume=pause)
            self.assertTrue(result["complete"])
            self.assertEqual(result["invalid"], 0)
            path = folder / result["run"]
            self.assertTrue(replay(path).done)
            row = next(iter(lines(path / "decisions.jsonl")))
            self.assertEqual(row["observation"]["squad"][2]["id"], "P244851")
            decisions = [d for w in season(path)["weeks"] for d in w["decisions"]]
            self.assertEqual([d["observation"] for d in decisions], sent)
            self.assertEqual(decisions[0]["numbered_action"], scripted(sent[0]))
            return sent

        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(
                play(root / "straight", False), play(root / "paused", True)
            )
