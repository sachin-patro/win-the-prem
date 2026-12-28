"""Exercise real CLI, simulation and accounting, with no provider traffic."""

import io
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from prem.__main__ import main
from prem.model import fake_client
from prem.openrouter import BASE, Budget, NoRedirect, OpenRouter
from prem.runner import ProviderFailure, decide, lines, read, replay

MODEL = "example/cheap"
KEY = "test-only-key"
OBS = {"phase": "prematch", "week": 1}
USAGE = dict(prompt_tokens=100, completion_tokens=20, total_tokens=120, cost=0.0001)


def respond(body):
    return dict(fake_client(body), usage=USAGE.copy())


class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(
            patch.dict(
                os.environ,
                OPENROUTER_API_KEY=KEY,
                PREM_BASE_URL="http://unused",
                PREM_API_KEY="unused",
            )
        )
        self.opener = self.enterContext(patch("prem.openrouter.build_opener"))
        self.send = self.opener.return_value.open
        self.output = io.StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.enterContext(redirect_stderr(self.output))

    def cli(self, *args):
        with patch("sys.argv", ["prem", *args, "--root", str(self.root)]):
            main()

    def usage(self):
        return read(self.root / "openrouter-usage.json")

    def test_preflight(self):
        args = ("evaluate", "--manager", "openrouter", "--model", MODEL)
        for extra in [
            [],
            ["--max-cost-usd", "0"],
            ["--max-cost-usd", "NaN"],
            ["--max-cost-usd", "1", "--output-price-limit", "-1"],
            ["--max-cost-usd", "1", "--model", "bad"],
            ["--max-cost-usd", "1", "--model", MODEL],
            ["--max-cost-usd", "1", "--resume"],
        ]:
            with self.subTest(extra=extra), self.assertRaises(SystemExit):
                self.cli(*args, *extra)
        with self.assertRaises(SystemExit):
            self.cli("season", "--manager", "codex", "--max-cost-usd", "1")
        del os.environ["OPENROUTER_API_KEY"]
        with self.assertRaises(SystemExit):
            self.cli(*args, "--max-cost-usd", "1")
        self.assertIn("OPENROUTER_API_KEY", self.output.getvalue())
        self.assertEqual(list(self.root.iterdir()), [])
        self.send.assert_not_called()

    def test_notebook_calls_are_reserved_and_restored(self):
        sent = []

        def reply(body):
            state = json.loads(body["messages"][-1]["content"])
            sent.append(state)
            data = respond(body)
            if len(sent) == 2:
                raise TimeoutError()
            if "notebook_results" not in state:
                op = (
                    dict(op="append", text="Check fitness.")
                    if state["observation"]["week"] == 1
                    else dict(op="read")
                )
                data["choices"][0]["message"]["content"] = json.dumps(dict(notebook=op))
            return data

        args = (
            "evaluate",
            "--manager",
            "openrouter",
            "--model",
            MODEL,
            "--preset",
            "smoke",
            "--control",
            "prematch",
            "--input-price-limit",
            "0",
        )
        with patch("prem.openrouter.post", side_effect=reply):
            with self.assertRaises(SystemExit):
                self.cli(*args, "--max-cost-usd", "1")
            self.assertEqual(len(sent), 2)
            self.cli(*args, "--max-cost-usd", "1", "--resume")
        self.assertEqual(sent[1], sent[2])
        self.assertEqual(
            [s["notebook_text"] for s in sent], [""] + ["Check fitness."] * 4
        )
        self.assertEqual(len(sent), 5)
        self.assertNotIn("notebook_results", sent[3])
        self.assertEqual(sent[4]["notebook_results"][0]["text"], "Check fitness.")
        self.assertEqual(self.usage()["totals"]["cost"], 0.0004)
        self.assertEqual(self.usage()["totals"]["calls"], 5)

    def test_last_affordable_call_requests_a_football_action(self):
        def thoughtful(body):
            data = respond(body)
            data["choices"][0]["message"]["reasoning"] = "Rotate the wingers."
            return data

        with patch("prem.openrouter.post", side_effect=thoughtful) as post:
            self.cli(
                "season",
                "--manager",
                "openrouter",
                "--model",
                MODEL,
                "--preset",
                "single",
                "--control",
                "prematch",
                "--input-price-limit",
                "0",
                "--max-cost-usd",
                "0.00325",
            )
        self.assertEqual(post.call_count, 1)
        payload = json.loads(post.call_args.args[0]["messages"][-1]["content"])
        self.assertTrue(payload["notebook_status"]["action_required"])
        self.assertTrue(read(next(self.root.glob("*/result.json")))["complete"])
        kept = [
            e for e in lines(next(self.root.glob("*/trace.jsonl"))) if "answer" in e
        ]
        self.assertEqual([e["reasoning"] for e in kept], ["Rotate the wingers."])

    def test_transport_and_correction(self):
        def reply(request, timeout):
            body = json.loads(request.data)
            data = respond(body)
            if self.send.call_count == 1:
                data["choices"][0]["message"]["content"] = "oops"
            return io.BytesIO(json.dumps(data).encode())

        self.send.side_effect = reply
        self.cli(
            "season",
            "--manager",
            "openrouter",
            "--model",
            MODEL,
            "--preset",
            "smoke",
            "--roster",
            "2026-27",
            "--club",
            "CHE",
            "--control",
            "prematch",
            "--max-cost-usd",
            "1",
            "--input-price-limit",
            "0.5",
        )
        self.assertEqual(self.send.call_count, 3)
        self.assertIsInstance(self.opener.call_args.args[0], NoRedirect)
        request = self.send.call_args_list[1].args[0]
        self.assertEqual(request.full_url, BASE + "/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer " + KEY)
        body = json.loads(request.data)
        self.assertEqual(body["model"], MODEL)
        self.assertEqual(
            body["provider"]["max_price"], dict(prompt=0.5, completion=4, request=0)
        )
        self.assertFalse(body["provider"]["allow_fallbacks"])
        self.assertTrue(json.loads(body["messages"][1]["content"])["correction"])
        result = read(next(self.root.glob("*/result.json")))
        self.assertTrue(result["complete"])
        self.assertTrue(replay(self.root / result["run"]).done)
        self.assertEqual(result["corrections"], 1)
        self.assertEqual(result["cost"], 0.0003)
        self.assertEqual(result["tokens"], 360)
        self.assertEqual([m["calls"] for m in self.usage()["matches"]], [2, 1])
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(KEY.encode(), path.read_bytes())

    def test_infrastructure_failure_stops_and_resumes(self):
        args = (
            "evaluate",
            "--manager",
            "openrouter",
            "--model",
            MODEL,
            "--model",
            "other/model",
            "--preset",
            "smoke",
            "--max-cost-usd",
            "1",
        )
        self.send.side_effect = HTTPError(BASE, 429, KEY, {}, io.BytesIO(KEY.encode()))
        with self.assertRaises(SystemExit) as failed:
            self.cli(*args)
        self.assertEqual(failed.exception.code, 1)
        self.assertEqual(self.send.call_count, 1)
        self.assertNotIn(KEY, self.output.getvalue())
        rows = read(self.root / "comparison.json")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["status"], "not_started")
        self.assertIn("Not started", (self.root / rows[1]["report"]).read_text())
        self.assertEqual(rows[0]["status"], "incomplete")
        self.assertEqual(rows[0]["record"]["p"], 0)
        reserved = self.usage()["totals"]["reserved"]
        self.assertGreater(reserved, 0)
        with patch("prem.openrouter.post", side_effect=respond) as post:
            self.cli(*args, "--resume")
            count = post.call_count
            self.cli(*args, "--resume")
            self.assertEqual(count, post.call_count)
        totals = self.usage()["totals"]
        self.assertEqual(totals["calls"], count + 1)
        self.assertEqual(totals["reserved"], reserved)
        self.assertEqual(totals["unconfirmed_calls"], 1)
        self.assertEqual(len(self.usage()["matches"]), 4)
        rows = read(self.root / "comparison.json")
        self.assertEqual([r["model"] for r in rows], [MODEL, "other/model"])
        self.assertEqual(rows[0]["record"], rows[1]["record"])
        self.assertTrue(
            all(r["delta"] is None and r["status"] == "complete" for r in rows)
        )
        self.assertTrue(all((self.root / r["report"]).exists() for r in rows))

    def test_interrupted_trials_keep_all_models_and_resume_once(self):
        args = (
            "evaluate",
            "--manager",
            "openrouter",
            "--roster",
            "2026-27",
            "--control",
            "prematch",
            "--max-cost-usd",
            "20",
            "--model",
            MODEL,
            "--model",
            "other/model",
        )
        trials = (*args, "--trials", "dev")
        comparison = self.root / "comparison.json"

        def reply(body):
            if post.call_count == 1:
                plan = read(comparison)
                self.assertEqual(
                    [(p["model"], p["seed"]) for p in plan],
                    [(m, s) for m in (MODEL, "other/model") for s in (1, 2, 3)],
                )
                for row in plan:
                    path = self.root / row["report"]
                    self.assertTrue(path.exists())
                    self.assertEqual(read(path.with_suffix(".json"))["planned"], 3)
            if post.call_count == 40:
                raise TimeoutError()
            if post.call_count == 41:
                self.assertEqual(read(comparison), stopped)
            if post.call_count == 78:  # Two eligible seeds before the third starts.
                partial = read(comparison)[0]["summary"]
                self.assertEqual(partial["n"], 2)
                self.assertIsNone(partial["mean"])
                self.assertIsNone(partial["ci95"])
            if post.call_count == 116:  # Second model begins.
                full = read(comparison)[0]["summary"]
                self.assertEqual(full["n"], 3)
                self.assertEqual(full["mean"], 0)
                self.assertIsNone(full["model_rank"])
            return respond(body)

        with patch("prem.openrouter.post", side_effect=reply) as post:
            with self.assertRaises(SystemExit) as failed:
                self.cli(*trials)
            self.assertEqual(failed.exception.code, 1)
            self.assertEqual(post.call_count, 40)
            stopped = read(comparison)
            self.assertEqual(
                [r["status"] for r in stopped],
                ["complete", "incomplete"] + ["not_started"] * 4,
            )
            first, second, third = stopped[:3]
            self.assertEqual(first["delta"], 0)
            self.assertEqual(second["record"]["p"], 1)
            self.assertIn("TimeoutError", second["failure"])
            self.assertEqual(second["usage"]["calls"], 2)
            self.assertGreater(second["diagnostics"]["reserved"], 0)
            self.assertEqual(second["diagnostics"]["attempts"], 1)
            self.assertIsNone(third["record"])
            self.assertIsNone(third["delta"])
            self.assertIn("TimeoutError", comparison.with_suffix(".md").read_text())
            report_path = (self.root / first["report"]).with_suffix(".json")
            result = read(report_path)
            self.assertEqual(result["completion"], 1 / 3)
            self.assertEqual(result["n"], 1)
            self.assertFalse(result["eligible"])
            self.assertIsNone(result["mean"])
            self.assertIsNone(result["ci95"])
            self.assertEqual(stopped[3]["summary"]["completion"], 0)

            for changed in (
                args,
                (*trials, "--model", "extra/model"),
                (*trials, "--club", "CHE"),
            ):
                with self.assertRaises(SystemExit) as invalid:
                    self.cli(*changed, "--resume")
                self.assertEqual(invalid.exception.code, 2)
                self.assertEqual(read(comparison), stopped)
                self.assertEqual(read(report_path), result)
            self.assertEqual(post.call_count, 40)
            self.cli(*trials, "--resume")
            self.cli(*trials, "--resume")
            self.assertEqual(post.call_count, 6 * 38 + 1)
        self.assertEqual(self.usage()["totals"]["calls"], 6 * 38 + 1)
        rows = read(comparison)
        self.assertEqual(len(rows), 6)
        for row in rows:
            self.assertTrue(row["eligible"])
            self.assertEqual(row["summary"]["mean"], 0)
            self.assertEqual(row["summary"]["ci95"], [0, 0])
            self.assertEqual(row["summary"]["model_rank"], 1)
            self.assertEqual(row["diagnostics"]["attempts"], 38)

    def test_exhausted_model_does_not_block_later_models(self):
        args = (
            "evaluate",
            "--manager",
            "openrouter",
            "--roster",
            "2026-27",
            "--control",
            "prematch",
            "--trials",
            "dev",
            "--max-cost-usd",
            "20",
            "--model",
            "bad/model",
            "--model",
            MODEL,
        )
        calls = {"bad/model": 0, MODEL: 0}
        outage = True

        def reply(body):
            nonlocal outage
            model = body["model"]
            calls[model] += 1
            if model == MODEL and calls[MODEL] == 2 and outage:
                outage = False
                raise TimeoutError()
            data = respond(body)
            if model == "bad/model":
                data["choices"][0]["message"]["content"] = '{"action": {"form'
            return data

        with patch("prem.openrouter.post", side_effect=reply):
            # An outage still pauses the comparison. Resuming passes the
            # exhausted model without another call and finishes the next one.
            for expected in (2, 3 * 38 + 1, 3 * 38 + 1):
                with self.assertRaises(SystemExit) as failed:
                    self.cli(*args, *(["--resume"] if calls[MODEL] else []))
                self.assertEqual(failed.exception.code, 1)
                self.assertEqual(calls, {"bad/model": 10, MODEL: expected})
        rows = read(self.root / "comparison.json")
        self.assertEqual(
            [r["status"] for r in rows],
            ["incomplete", "not_started", "not_started"] + ["complete"] * 3,
        )
        bad, good = rows[0], rows[3]
        self.assertEqual(bad["diagnostics"]["failure_type"], "attempts_exhausted")
        self.assertIsNone(bad["summary"]["mean"])
        self.assertEqual(good["summary"]["mean"], 0)
        self.assertIsNone(good["summary"]["model_rank"])

    def test_shared_limit_across_models_and_restarts(self):
        with patch("prem.openrouter.post", side_effect=respond) as post:
            args = (
                "evaluate",
                "--manager",
                "openrouter",
                "--model",
                MODEL,
                "--model",
                "other/model",
                "--preset",
                "smoke",
                "--control",
                "prematch",
                "--input-price-limit",
                "0",
            )
            # Set aside 800 output tokens at $4/M plus the first two mock charges.
            limit = "0.00331"
            with self.assertRaises(SystemExit):
                self.cli(*args, "--max-cost-usd", limit)
            self.assertEqual(post.call_count, 2)
            self.assertIn("budget stop", self.output.getvalue())
            with self.assertRaises(SystemExit):
                self.cli(*args, "--max-cost-usd", limit, "--resume")
            self.assertEqual(post.call_count, 2)
            self.cli(*args, "--max-cost-usd", "1", "--resume")
            self.assertEqual(post.call_count, 4)
            self.assertEqual(self.usage()["totals"]["cost"], 0.0004)

    def test_correction_needs_its_own_reservation(self):
        ledger = Budget(self.root, "0.00325", input_rate=0)
        agent = OpenRouter(MODEL, ledger, "season")
        invalid = dict(usage=USAGE, choices=[dict(message=dict(content="oops"))])
        with patch("prem.openrouter.post", return_value=invalid) as post:
            with self.assertRaisesRegex(ProviderFailure, "budget stop"):
                decide(OBS, agent, lambda action: None)
            self.assertEqual(post.call_count, 1)
            self.assertEqual(agent.usage["cost"], 0.0001)

    def test_cli_budget_stop_and_resume_on_the_tenth_attempt(self):
        args = (
            "evaluate",
            "--manager",
            "openrouter",
            "--model",
            MODEL,
            "--preset",
            "smoke",
            "--control",
            "prematch",
            "--input-price-limit",
            "0",
        )
        sent = []

        def reply(body):
            payload = json.loads(body["messages"][-1]["content"])
            sent.append(payload)
            data = respond(body)
            if len(sent) < 10:
                data["choices"][0]["message"]["content"] = json.dumps(
                    {"action": {"week": 1}, "note": "Remember fitness."}
                )
            return data

        with patch("prem.openrouter.post", side_effect=reply):
            # Nine charges plus a $0.0032 reservation would exceed this cap.
            with self.assertRaises(SystemExit):
                self.cli(*args, "--max-cost-usd", "0.00405")
            self.assertEqual(len(sent), 9)
            root = self.root / read(self.root / "report.json")["pairs"][0]["candidate"]
            stopped = read(root / "result.json")
            self.assertEqual(stopped["failure_type"], "provider")
            self.assertIn("budget stop", stopped["failure"])
            self.assertEqual(
                (stopped["attempts"], stopped["invalid"], stopped["decisions"]),
                (9, 9, 0),
            )
            self.assertEqual(stopped["cost"], 0.0009)
            self.cli(*args, "--max-cost-usd", "0.005", "--resume")
        self.assertEqual(sent[9]["note"], "Remember fitness.")
        self.assertEqual(sent[9]["correction"]["attempt"], 10)
        self.assertEqual(sent[9]["correction"]["previous_action"], {"week": 1})
        self.assertIsNone(sent[10]["correction"])
        self.assertEqual(len(sent), 11)
        self.assertFalse((root / "pending.json").exists())
        final = read(root / "result.json")
        self.assertTrue(final["complete"])
        self.assertEqual(final["first_attempt_validity"], 0.5)
        self.assertEqual(final["corrections"], 9)
        self.assertEqual(final["cost"], 0.0011)
        self.assertEqual(self.usage()["totals"]["cost"], final["cost"])
        self.assertTrue(replay(root).done)

    def test_unknown_and_excess_charges(self):
        for i, response in enumerate(
            [TimeoutError(KEY), {}, {"cost": -1}, dict(USAGE, cost=1), {"cost": 0.001}]
        ):
            with self.subTest(response=response):
                ledger = Budget(self.root / str(i), 2)
                agent = OpenRouter(MODEL, ledger, "season")
                with (
                    patch(
                        "prem.openrouter.post",
                        side_effect=[
                            response
                            if isinstance(response, Exception)
                            else dict(usage=response)
                        ],
                    ),
                    self.assertRaises(ProviderFailure) as exc,
                ):
                    agent(OBS, None)
                self.assertNotIn(KEY, str(exc.exception))
                self.assertEqual(agent.usage["calls"], 1)
                if i < 3:
                    self.assertGreater(agent.usage["reserved"], 0)
                else:
                    self.assertEqual(agent.usage["cost"], response["cost"])

    def test_long_replies_are_uncapped_and_charged_in_full(self):
        agent = OpenRouter(MODEL, Budget(self.root, "0.05"), "season")
        long = dict(
            prompt_tokens=100, completion_tokens=20_000, total_tokens=20_100, cost=0.08
        )
        data = dict(usage=long, choices=[dict(message=dict(content='{"action":{}}'))])
        with patch("prem.openrouter.post", return_value=data) as post:
            self.assertEqual(agent(OBS, None), {})
            with self.assertRaisesRegex(ProviderFailure, "budget stop"):
                agent(OBS, None)
        self.assertEqual(post.call_count, 1)
        self.assertNotIn("max_tokens", post.call_args.args[0])
        self.assertEqual(agent.usage["cost"], 0.08)
        self.assertEqual(agent.usage["reserved"], 0)

    def test_simultaneous_reservations(self):
        def reserve(name):
            ledger = Budget(self.root, 0.005)
            try:
                ledger.reserve(name, dict(model=MODEL, messages=[]), OBS, False)
                return True
            except ProviderFailure:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(reserve, ["run1", "run2"])), 1)
        self.send.assert_not_called()

    def test_touchline(self):
        with patch("prem.openrouter.post", side_effect=respond) as post:
            self.cli(
                "touchline",
                "--manager",
                "openrouter",
                "--model",
                MODEL,
                "--max-cost-usd",
                "1",
                "--count",
                "1",
            )
        self.assertEqual(post.call_count, len(read(self.root / "touchline.json")))
        self.assertEqual(self.usage()["totals"]["calls"], post.call_count)
