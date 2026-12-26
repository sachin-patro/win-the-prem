"""Check public season information against raw fixture and event records."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.football import Invalid, hold, opening
from prem.league import League, Scenario
from prem.model import Model, fake_client
from prem.notebook import DOCUMENT, JOURNAL
from prem.runner import commit, encode, lines, replay, run, scripted
from tests.test_notebook import tool


class ReportTests(unittest.TestCase):
    def test_remaining_public_schedule_and_recovery(self):
        league = League(Scenario(preset="congested", injury=True))
        obs = league.observe()
        full = obs["remaining_fixtures"]
        self.assertEqual(len(full), 38)
        self.assertEqual(
            [f["week"] for f in full if f["short_rest_before"]], list(range(31, 37))
        )
        for week, fixture in enumerate(full, 1):
            home, away = league.pairing("FUL")
            self.assertEqual(
                fixture,
                dict(
                    week=week,
                    home=home == "FUL",
                    opponent=away if home == "FUL" else home,
                    short_rest_before=week in league.sc.short,
                ),
            )
            self.assertEqual(obs["remaining_fixtures"], full[week - 1 :])
            self.assertEqual(obs["short_rest"], week + 1 in league.sc.short)
            self.assertNotIn("seed", encode(obs))
            while league.week == week:
                obs = commit(league, obs, scripted(obs))
        self.assertNotIn("remaining_fixtures", obs)
        self.assertEqual(
            len(League(Scenario(preset="smoke")).observe()["remaining_fixtures"]), 2
        )

    def test_away_opener_counts_every_shot(self):
        league = League(Scenario(roster="2026-27", club="CHE", seed=5))
        obs = league.submit_matchweek(opening(league.observe(), strongest=True))
        while league.current:
            obs = league.submit_touchline_action(hold(obs))
        last = obs["last_match"]
        self.assertEqual(last["recent_minutes"], [76, 90])
        report = league.reports[1]
        self.assertEqual(report["fixture"], "01-FUL-CHE")
        self.assertFalse(report["home"])
        self.assertEqual(report["score"], [0, 2])
        self.assertEqual(report["totals"], last["totals"])
        game = next(
            g for g in league.last_week["games"] if g["id"] == report["fixture"]
        )
        for key, team, total, recent in [("us", 1, 18, 3), ("them", 0, 9, 2)]:
            self.assertEqual(last["recent"][key]["shots"], recent)
            self.assertEqual(report["totals"][key]["shots"], total)
            shots = [
                e for e in game["events"] if e["team"] == team and e["kind"] == "shot"
            ]
            self.assertEqual(len(shots), total)
            self.assertEqual(sum(e["minute"] >= 76 for e in shots), recent)
            self.assertEqual(
                report["totals"][key]["xg"], round(sum(e["xg"] for e in shots), 3)
            )
        self.assertEqual(sum(e["kind"] == "shot" for e in report["events"]), 27)

    def test_player_workloads_and_tactics_from_match_events(self):
        league = League(Scenario(roster="2026-27"))
        obs = league.observe()
        seen = set()
        while not league.done:
            week = league.week
            while league.week == week:
                obs = commit(league, obs, scripted(obs))
            report = league.reports[week]
            team = report["team"]
            game = next(
                g for g in league.last_week["games"] if g["id"] == report["fixture"]
            )
            starting = game["starting"][team]
            self.assertEqual(
                report["starting"], {k: starting[k] for k in ("xi", "plan", "slots")}
            )
            # Independently count time on the pitch, including dismissals and forced exits.
            active = set(starting["xi"])
            minutes = {}
            previous = 0
            highlights = []
            for event in game["events"]:
                if event["kind"] in ("turnover", "progress"):
                    continue
                highlights.append((event["kind"], event["team"], event["minute"]))
                if event["team"] != team:
                    continue
                seen.add(event["kind"])
                for pid in active:
                    minutes[pid] = minutes.get(pid, 0) + event["minute"] - previous
                previous = event["minute"]
                if "xi" in event:
                    active = set(event["xi"])
                elif event["kind"] in ("injury", "red"):
                    active.remove(event["player"])
            for pid in active:
                minutes[pid] = minutes.get(pid, 0) + 90 - previous
            self.assertEqual(
                {p["id"]: p["minutes"] for p in report["players"]}, minutes
            )
            self.assertEqual(
                highlights,
                [(e["kind"], e["team"], e["minute"]) for e in report["events"]],
            )
            for p in report["players"]:
                own = [e for e in game["events"] if e.get("player") == p["id"]]
                for kind, field in (
                    ("shot", "shots"),
                    ("yellow", "yellow"),
                    ("red", "red"),
                ):
                    self.assertEqual(p[field], sum(e["kind"] == kind for e in own))
                self.assertEqual(
                    p["goals"], sum(e.get("outcome") == "goal" for e in own)
                )
                self.assertEqual(p["xg"], round(sum(e.get("xg", 0) for e in own), 3))
            for event in report["events"]:
                if event["team"] != team:
                    self.assertFalse(
                        {"player", "xi", "weeks", "slots", "subs", "vacant"}
                        & event.keys()
                    )
            changes = [e for e in game["events"] if e["team"] == team and "subs" in e]
            self.assertEqual(
                [
                    (e["plan"], e["subs"], e["slots"])
                    for e in report["events"]
                    if "subs" in e
                ],
                [(e["plan"], e["subs"], e["slots"]) for e in changes],
            )
        self.assertTrue({"change", "injury", "red"} <= seen)

    def test_reflection_lookup_resume_and_new_season(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        sc = Scenario(roster="2026-27")
        reflected = {}
        paused = []

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            results = state.get("notebook_results", [])
            self.assertNotRegex(encode(state), r"seed|P\d{4,}|FULT\d+-")
            if obs["phase"] == "full_time":
                self.assertNotIn("remaining_fixtures", obs)
                self.assertNotIn("news", obs)
                reflected[obs["week"]] = obs
                if not results:
                    return tool("append", text=f"Week {obs['week']} reviewed.\n")
                return tool("done")
            if obs["phase"] == "prematch":
                week = obs["week"]
                if week in (1, 13, 20):
                    if not results:
                        return tool("report", week=week)
                    self.assertIn("error", results[0])
                    if len(results) == 1:
                        return tool("report", opponent=obs["opponent"])
                    if week in (1, 13):
                        self.assertIn("error", results[1])
                    else:
                        # Fulham host Spurs in week 20 after visiting them in week 13.
                        self.assertEqual(results[1]["report"], reflected[13])
                    if len(results) == 2:
                        return tool("reflect")
                if week == 30:
                    if not results:
                        self.assertIn("Week 20 reviewed", state["notebook_text"])
                        self.assertNotIn("notebook_results", state)
                        self.assertNotIn("events", obs)
                        return tool("report", week=20)
                    self.assertEqual(results[0]["report"], reflected[20])
                    if not paused:
                        paused.append(state)
                        raise KeyboardInterrupt
                    self.assertEqual(state, paused[0])
            return fake_client(body)

        manager = Model(client=client)
        first = run(sc, "fake", manager, root)
        self.assertEqual(first["failure_type"], "interrupted")
        result = run(sc, "fake", manager, root, resume=True)
        self.assertTrue(result["complete"])
        path = root / result["run"]
        self.assertTrue(replay(path).done)
        self.assertEqual(
            (path / DOCUMENT).read_text(),
            "Week 1 reviewed.\nWeek 13 reviewed.\nWeek 20 reviewed.\n",
        )
        self.assertTrue(all(pid.isdigit() for pid in reflected[20]["starting"]["xi"]))
        self.assertCountEqual(
            reflected[20]["starting"]["xi"],
            [p["id"] for p in reflected[20]["players"][:11]],
        )
        # Lookup replay must respect the time of the request, even when the
        # replaying engine already has all 38 completed fixtures in memory.
        journal = list(lines(path / JOURNAL))
        journal[-1]["result"]["report"]["score"] = [50, 50]
        (path / JOURNAL).write_text("".join(encode(e) + "\n" for e in journal))
        with self.assertRaisesRegex(Invalid, "Divergent notebook"):
            replay(path)

        def fresh(body):
            state = json.loads(body["messages"][-1]["content"])
            self.assertEqual(state["note"], "")
            self.assertEqual(state["notebook_text"], "")
            if not state.get("notebook_results"):
                return tool("report", week=20)
            self.assertIn("error", state["notebook_results"][0])
            self.assertEqual(state["notebook_results"][0]["length"], 0)
            return fake_client(body)

        manager.client = fresh
        other = run(sc, "fake", manager, root / "fresh", limit=1)
        self.assertEqual((root / "fresh" / other["run"] / DOCUMENT).read_bytes(), b"")
