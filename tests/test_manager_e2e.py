"""Exercise the actual CLI, transport, persistence and reports using loopback only."""

import json
import os
import subprocess
import sys
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile

from prem.football import opening
from prem.runner import encode, lines, read, scripted


class ManagerCliTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.requests = []
        self.windows = 0
        self.responses = []

        class Provider(BaseHTTPRequestHandler):
            def do_POST(handler):
                body = json.loads(
                    handler.rfile.read(int(handler.headers["content-length"]))
                )
                payload = json.loads(body["messages"][-1]["content"])
                obs = payload["observation"]
                if obs["phase"] == "window":
                    # These tests cover match decisions with an unchanged squad.
                    self.windows += 1
                    reply = {"action": dict(week=obs["week"], enter=False)}
                else:
                    self.requests.append(payload)
                    reply = self.responses.pop(0) if self.responses else "legal"
                if callable(reply):
                    reply = reply(obs)
                if reply == "outage":
                    handler.send_error(503)
                    return
                if reply == "legal":
                    action = scripted(obs)
                    # An empty bench is legal, even if a poor tactical choice.
                    if obs["phase"] == "prematch":
                        action["bench"] = []
                    reply = {"action": action}
                data = encode(
                    dict(
                        choices=[
                            dict(
                                message=dict(
                                    content=reply
                                    if isinstance(reply, str)
                                    else encode(reply)
                                )
                            )
                        ],
                        usage=dict(total_tokens=20, cost=0.001),
                    )
                ).encode()
                handler.send_response(200)
                handler.send_header("Content-Type", "application/json")
                handler.send_header("Content-Length", str(len(data)))
                handler.end_headers()
                handler.wfile.write(data)

            def log_message(handler, *args):
                pass

        self.server = self.enterContext(HTTPServer(("127.0.0.1", 0), Provider))
        thread = Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        )
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.shutdown)

    def cli(self, *args, code=0):
        env = dict(
            os.environ,
            PREM_BASE_URL=f"http://127.0.0.1:{self.server.server_port}/v1",
            no_proxy="*",
            NO_PROXY="*",
        )
        for key in (
            "PREM_API_KEY",
            "OPENROUTER_API_KEY",
            "OPENAI_API_KEY",
            "CODEX_API_KEY",
        ):
            env.pop(key, None)
        p = subprocess.run(
            [sys.executable, "-m", "prem", *args],
            env=env,
            timeout=30,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)

    def evaluate(self, *extra, code=0, preset="smoke"):
        self.cli(
            "evaluate",
            "--manager",
            "model",
            "--model",
            "test",
            "--club",
            "CHE",
            "--preset",
            preset,
            "--roster",
            "2026-27",
            "--root",
            str(self.root),
            *extra,
            code=code,
        )
        report = read(self.root / "report.json")
        self.assertEqual(report["n"], 0)
        self.pair = report["pairs"][0]
        self.folder = self.root / self.pair["candidate"]
        return read(self.folder / "result.json")

    def test_archived_run_replays_but_cannot_be_rescored_on_resume(self):
        with ZipFile(
            Path(__file__).resolve().parents[1] / "results/examples/example.zip"
        ) as archive:
            archive.extractall(self.root)
        root = self.root / "paired"
        report = root / "report.json"
        original = report.read_bytes()
        candidate = root / read(report)["pairs"][0]["candidate"]
        self.cli("replay", str(candidate))
        self.cli(
            "evaluate",
            "--manager",
            "model",
            "--model",
            "test",
            "--root",
            str(root),
            "--resume",
            code=2,
        )
        self.assertEqual(report.read_bytes(), original)
        self.assertFalse(self.requests)

    def test_corrections_identify_lineup_roles_and_ignored_market_fields(self):
        # Four forwards for a 4-3-3, then a signing outside a transfer window.
        plan = dict(
            week=1,
            formation="4-3-3",
            press="balanced",
            route="wide",
            cover="balanced",
            outlet=False,
            xi=[2, 7, 13, 14, 12, 5, 8, 3, 6, 11, 9],
            bench=[18],
        )
        fixed = dict(plan, xi=[2, 7, 13, 14, 12, 5, 18, 3, 6, 11, 9], bench=[8])
        self.responses = [
            {"action": plan},
            {"action": dict(fixed, sign=17)},
            {"action": fixed},
        ]
        result = self.evaluate("--control", "full")
        self.assertTrue(result["complete"])
        self.assertEqual(result["invalid"], 2)
        start, shape, reserve = self.requests[:3]
        self.assertEqual(start["observation"], shape["observation"])
        self.assertEqual(start["observation"], reserve["observation"])
        error = shape["correction"]["error"]
        self.assertEqual(shape["correction"]["previous_action"], plan)
        self.assertIn("M (2/3) #5 Morgan Rogers, #3 Cole Palmer", error)
        self.assertIn("F (4/3) #8 Pedro Neto", error)
        self.assertIn("#9 Danny Welbeck", error)
        self.assertEqual(error.count("#"), 11)
        self.assertNotRegex(error, r"P[0-9]{4,}")
        self.assertIn("window closed", reserve["correction"]["error"])
        window, row, *_ = lines(self.folder / "decisions.jsonl")
        self.assertEqual(window["action"], dict(week=1, enter=False))
        self.assertEqual(row["errors"][0]["error"], error)
        self.assertEqual(row["attempts"], 3)
        self.assertIsNone(self.requests[3]["correction"])
        self.cli("replay", str(self.folder))

    def test_live_formation_feedback_uses_proposed_subs_with_ten_players(self):
        def swap(obs):
            return {"action": dict(stop=obs["stop"], subs=[[15, 9], [1, 18]])}

        # Start 4-4-2 so the swap leaves three forwards after the red card.
        self.responses = [lambda obs: {"action": opening(obs)}, swap]
        result = self.evaluate("--control", "full", "--seed", "128")
        self.assertIn("red", self.requests[1]["observation"]["reasons"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["invalid"], 1)
        before, retry = self.requests[1:3]
        self.assertEqual(before["observation"], retry["observation"])
        error = retry["correction"]["error"]
        self.assertIn("F (3/2)", error)
        self.assertIn("#9 Danny Welbeck", error)
        self.assertNotIn("#15 ", error)
        self.assertNotIn("#5 Morgan Rogers", error)
        self.assertIn("Vacancies", error)
        self.assertEqual(error.count("#"), 10)
        self.assertIsNone(self.requests[3]["correction"])
        self.cli("replay", str(self.folder))

    def test_single_match_stops_before_a_second_kickoff_and_replays_unscored(self):
        result = self.evaluate("--control", "full", preset="single")
        self.assertTrue(result["complete"])
        self.assertEqual(result["record"]["p"], 1)
        self.assertIsNone(self.pair["delta"])
        self.assertGreater(len(self.requests), 1)
        self.assertEqual(self.requests[0]["observation"]["phase"], "prematch")
        for payload in self.requests[1:]:
            self.assertEqual(payload["observation"]["fixture"], "01-FUL-CHE")
        for side in ("candidate", "baseline"):
            folder = self.root / self.pair[side]
            self.assertEqual(len(list(lines(folder / "matches.jsonl"))), 1)
            self.cli("replay", str(folder))
        self.cli("view", str(self.root))
        self.assertTrue((self.root / "replay.html").is_file())

    def test_slot_correction_substitution_and_replay(self):
        def kickoff(obs):
            return {"action": dict(scripted(obs), slots={"RB": 4, "LB": "7"})}

        def revise(obs):
            return {"action": dict(stop=obs["stop"], subs=[[4, 13]], slots={"RB": 13})}

        self.responses = [
            lambda obs: {"action": dict(scripted(obs), slots={"RB": 2})},
            kickoff,
            revise,
        ]
        r = self.evaluate("--control", "full", preset="single")
        self.assertTrue(r["complete"])
        self.assertEqual(r["invalid"], 1)
        first, retry, live, changed = self.requests[:4]
        self.assertEqual(first["observation"], retry["observation"])
        self.assertIn("goalkeeper", retry["correction"]["error"])
        for request, number in ((live, "4"), (changed, "13")):
            xi = request["observation"]["xi"]
            self.assertEqual(next(p["id"] for p in xi if p["slot"] == "RB"), number)
            self.assertNotRegex(encode(request), r"P[0-9]{4,}|CHET1-")
        self.cli("replay", str(self.folder))
        self.cli("view", str(self.root))
        from prem.viewer import season

        week = season(self.folder)["weeks"][0]
        self.assertEqual(week["decisions"][1]["action"]["slots"]["RB"], "4")
        self.assertEqual(week["game"]["starting"][1]["slots"]["RB"], "P225796")

    def test_fifth_request_on_last_attempt_and_full_time_report(self):
        self.responses = [{"action": {}}] * 9 + [
            {"notebook": {"op": "append", "text": "First game"}},
            {"notebook": {"op": "search", "find": "game"}},
            {"notebook": {"op": "replace", "find": "First", "text": "Opening"}},
            {"notebook": {"op": "read"}},
            {"notebook": {"op": "reflect"}},
            "legal",
            {"notebook": {"op": "done"}},
            {"notebook": {"op": "report", "week": 1}},
            "legal",
        ]
        result = self.evaluate("--control", "prematch")
        self.assertTrue(result["complete"])
        self.assertEqual(result["invalid"], 9)
        self.assertEqual(len(self.requests), 18)
        action = self.requests[14]
        self.assertEqual(action["correction"]["attempt"], 10)
        self.assertEqual(action["notebook_results"][3]["text"], "Opening game")
        for request in self.requests[12:]:
            self.assertEqual(request["notebook_text"], "Opening game")
        self.assertEqual(action["notebook_results"][4]["op"], "reflect")
        self.assertEqual(
            self.requests[15]["observation"],
            self.requests[-1]["notebook_results"][0]["report"],
        )
        self.cli("replay", str(self.folder))

    def test_notebook_before_a_legal_hold(self):
        self.responses = [
            {"notebook": {"op": "append", "text": "## Plan\nHold at half time."}},
            "legal",
            {"notebook": {"op": "search", "find": "Hold"}},
            lambda obs: {"action": {"stop": obs["stop"], "hold": True}},
        ]
        result = self.evaluate("--control", "full", preset="single")
        self.assertTrue(result["complete"])
        self.assertEqual(result["calls"], result["decisions"] + 2)
        self.assertNotIn("notebook_results", self.requests[2])
        self.assertEqual(
            self.requests[2]["observation"], self.requests[3]["observation"]
        )
        self.assertEqual(
            self.requests[3]["notebook_results"][0]["text"], "Hold at half time."
        )
        self.cli("replay", str(self.folder))

    def test_tenth_attempt_then_new_decision(self):
        self.responses = ["bad JSON", {"wrong": "wrapper"}] + [
            {"action": {"week": i}} for i in range(3, 10)
        ]
        r = self.evaluate("--control", "prematch")
        self.assertTrue(r["complete"])
        self.assertEqual((r["attempts"], r["invalid"], r["calls"]), (11, 9, 11))
        self.assertEqual(
            (r["assigned_decisions"], r["first_attempt_validity"]), (2, 0.5)
        )
        self.assertAlmostEqual(r["cost"], 0.011)
        self.assertEqual(len(self.requests), 11)
        self.assertEqual(
            self.requests[1]["correction"]["previous_response"], "bad JSON"
        )
        for i in range(1, 10):
            payload = self.requests[i]
            self.assertEqual(payload["observation"], self.requests[0]["observation"])
            self.assertEqual(payload["correction"]["attempt"], i + 1)
            if i >= 3:
                self.assertEqual(payload["correction"]["previous_action"], {"week": i})
                self.assertIn("Missing fields", payload["correction"]["error"])
        self.assertIsNone(self.requests[-1]["correction"])
        row = next(lines(self.folder / "decisions.jsonl"))
        self.assertEqual(row["attempts"], 10)
        self.assertEqual(row["source"], "model")
        self.assertEqual(row["action"]["bench"], [])
        self.assertIn("1/2 (50.0%)", (self.root / "report.md").read_text())
        self.cli("replay", str(self.folder))
        self.cli("view", str(self.root))
        self.assertTrue((self.root / "replay.html").exists())

    def test_ten_rejections_at_live_stop_are_terminal(self):
        self.responses = ["legal"] + [{"action": {"stop": "stale", "hold": True}}] * 10
        r = self.evaluate(code=1)
        self.assertEqual(r["failure_type"], "attempts_exhausted")
        self.assertEqual((r["decisions"], r["attempts"], r["invalid"]), (2, 12, 10))
        self.assertAlmostEqual(r["first_attempt_validity"], 2 / 3)
        self.assertEqual(r["record"]["p"], 0)
        self.assertIsNone(self.pair["delta"])
        self.assertEqual(len(r["pending_errors"]), 10)
        self.assertEqual(list(lines(self.folder / "matches.jsonl")), [])
        self.assertTrue(
            all(
                q["observation"] == self.requests[1]["observation"]
                for q in self.requests[1:]
            )
        )
        self.assertEqual(self.evaluate("--resume", code=1), r)
        self.assertEqual(len(self.requests), 11)
        self.cli("replay", str(self.folder))

    def test_outage_after_nine_rejections_does_not_reset_or_consume_limit(self):
        self.responses = [{"action": {}}] * 9 + ["outage", {"action": {"week": 1}}]
        r = self.evaluate(code=1)
        self.assertEqual(r["failure_type"], "provider")
        self.assertEqual((r["invalid"], r["attempts"], r["calls"]), (9, 10, 11))
        self.assertEqual(len(self.requests), 10)
        r = self.evaluate("--resume", code=1)
        self.assertEqual(r["failure_type"], "attempts_exhausted")
        self.assertEqual((r["invalid"], r["attempts"], r["calls"]), (10, 11, 12))
        self.assertAlmostEqual(r["cost"], 0.011)
        self.assertEqual(self.windows, 1)
        self.assertEqual(self.requests[9], self.requests[10])
        self.assertEqual(self.requests[10]["correction"]["attempt"], 10)
        self.assertEqual(r["decisions"], 1)

    def test_touchline_exhaustion_has_no_continuation(self):
        self.responses = [{"action": {}}] * 10
        self.cli(
            "touchline",
            "--manager",
            "model",
            "--model",
            "test",
            "--root",
            str(self.root),
            "--count",
            "1",
            code=1,
        )
        report = read(self.root / "touchline.json")
        self.assertEqual(len(report), 1)
        result = next(iter(report.values()))
        self.assertEqual(result["failure_type"], "attempts_exhausted")
        self.assertEqual(result["attempts"], 10)
        self.assertNotIn("rows", result)
        self.assertEqual(len(self.requests), 10)
