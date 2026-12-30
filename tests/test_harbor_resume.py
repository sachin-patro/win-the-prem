"""Run the launcher, agent, sidecar and verifier locally. Stub only Harbor and providers."""

import asyncio
import json
import os
import shlex
import sqlite3
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from harbor_prem.__main__ import main
from harbor_prem.checkpoint import exclusive, load_checkpoint, save_checkpoint
from harbor_prem.episode import create_server
from harbor_prem.verify import grade
from prem.football import Invalid
from prem.league import HELD_OUT, Scenario
from prem.model import fake_client
from prem.runner import ProviderFailure, encode, read, save, strongest
from prem.study import evaluate

with patch.dict(sys.modules, {"harbor.agents.base": SimpleNamespace(BaseAgent=object)}):
    import harbor_prem.agent as agents


class MockHarbor:
    interrupt = None

    def __init__(self):
        self.seeds = []
        self.contexts = []

    def __call__(self, cmd, env, check):
        task = Path(cmd[cmd.index("-p") + 1])
        job = Path(cmd[cmd.index("--jobs-dir") + 1]) / cmd[cmd.index("--job-name") + 1]
        trial = job / "trial"
        source = trial / "artifacts/episode"
        verifier = trial / "verifier"
        verifier.mkdir(parents=True)
        agent = getattr(agents, cmd[cmd.index("--agent") + 1].split(":")[1])()
        agent.logs_dir = trial
        settings = read(task / "environment/settings.json")
        self.seeds.append(settings["scenario"]["seed"])
        with create_server(settings, source, ("127.0.0.1", 0)) as server:
            thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()

            async def execute(command, timeout_sec):
                args = shlex.split(command)
                if args[0] == "cat":
                    docs = "".join(
                        (task / "environment" / name).read_text() for name in args[1:]
                    )
                    return SimpleNamespace(return_code=0, stdout=docs)
                body = args[2].encode() if len(args) == 3 else None
                if body and self.interrupt == (
                    self.seeds[-1],
                    json.loads(body)["turn"],
                ):
                    self.interrupt = None
                    raise KeyboardInterrupt
                route = "/submit" if body else "/observe"
                with urlopen(
                    f"http://127.0.0.1:{server.server_port}" + route, body, timeout=10
                ) as response:
                    return SimpleNamespace(return_code=0, stdout=response.read())

            async def play():
                environment = SimpleNamespace(exec=execute)
                await agent.setup(environment)
                self.contexts.append(SimpleNamespace())
                await agent.run(
                    (task / "instruction.md").read_text(),
                    environment,
                    self.contexts[-1],
                )

            try:
                with patch.dict(os.environ, env, clear=True):
                    asyncio.run(play())
            except ProviderFailure:
                save(job / "result.json", dict(stats=dict(n_errored_trials=1)))
                return
            finally:
                server.shutdown()
                thread.join()
        grade(read(task / "tests/settings.json"), source, verifier)
        save(
            job / "result.json",
            dict(stats=dict(n_completed_trials=1, n_errored_trials=0)),
        )


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.temp / "run"
        self.harbor = MockHarbor()
        self.enterContext(patch("harbor_prem.__main__.subprocess.run", self.harbor))
        self.enterContext(patch.dict(os.environ, OPENROUTER_API_KEY="test-only"))
        self.post = self.enterContext(patch("prem.openrouter.post"))
        self.router = (
            "--agent",
            "openrouter",
            "--model",
            "example/test",
            "--max-cost-usd",
            "1",
        )

    def cli(self, *args):
        with patch("sys.argv", ["harbor_prem", "--root", str(self.root), *args]):
            main()

    def report(self):
        return read(self.root / "report.json")

    def test_official_interruption_and_native_score(self):
        def policy(body):
            state = json.loads(body["messages"][-1]["content"])
            raw = encode(dict(action=strongest(state["observation"], None)))
            return dict(
                choices=[dict(message=dict(content=raw))],
                usage=dict(
                    cost=0.0001, prompt_tokens=10, completion_tokens=5, total_tokens=15
                ),
            )

        self.post.side_effect = policy
        self.harbor.interrupt = (1002, 6)
        with self.assertRaisesRegex(SystemExit, "Interrupted"):
            self.cli(*self.router, "--official")
        partial = self.report()
        self.assertEqual(
            [p["status"] for p in partial["pairs"]],
            ["complete", "incomplete", "not_started"],
        )
        self.assertEqual(
            (partial["completed"], partial["n"], partial["planned"]), (1, 1, 3)
        )
        self.assertEqual(partial["pairs"][1]["turns"], 6)
        first, second, third = partial["pairs"]
        self.assertEqual(second["usage"]["calls"], 6)
        self.assertEqual(third["usage"]["calls"], 0)
        self.assertAlmostEqual(
            partial["usage"]["cost"], first["usage"]["cost"] + 0.0006
        )
        self.assertIsNone(partial["mean"])
        self.assertIsNone(partial["ci95"])
        self.assertFalse(partial["eligible"])
        with self.assertRaises(SystemExit):
            self.cli(*self.router, "--resume", "--preset", "standard", "--seed", "1001")
        self.cli(*self.router, "--official", "--resume")
        report = self.report()
        self.assertEqual(report["pairs"][0], partial["pairs"][0])
        calls = sum(p["turns"] for p in report["pairs"])
        self.assertEqual(report["usage"]["calls"], calls)
        self.assertAlmostEqual(report["usage"]["cost"], calls * 0.0001)
        self.assertEqual(report["limit_usd"], 1)
        for pair in report["pairs"]:
            self.assertEqual(pair["usage"]["calls"], pair["turns"])
        self.assertTrue(report["success"])
        self.cli(*self.router, "--official", "--resume")
        self.assertEqual(self.post.call_count, calls)
        self.assertEqual(self.harbor.seeds, [1001, 1002, 1002, 1003])
        native = evaluate(
            self.temp / "native",
            [Scenario(club="CHE", roster="2026-27", seed=s) for s in HELD_OUT[:3]],
            "strongest",
        )
        for key in (
            "completed",
            "planned",
            "n",
            "completion",
            "eligible",
            "mean",
            "ci95",
        ):
            self.assertEqual(report[key], native[key])
        for pair, expected in zip(report["pairs"], native["pairs"], strict=True):
            for key in ("seed", "record", "delta", "eligible"):
                self.assertEqual(pair[key], expected[key])
        reward = (self.root / report["pairs"][0]["study"]).parent / "reward.json"
        save(reward, dict(completed=1, points_above_adaptive=123))
        with self.assertRaisesRegex(SystemExit, "Inconsistent verifier reward"):
            self.cli(*self.router, "--official", "--resume")
        self.assertEqual(len(self.harbor.seeds), 4)

    def test_rate_limit_and_ledger(self):
        sent = []

        def reply(body):
            sent.append(json.loads(body["messages"][-1]["content"]))
            if len(sent) == 3:
                raise HTTPError("mock", 429, "rate limit", {}, None)
            data = fake_client(body)
            data["usage"] = dict(
                cost=0.0001, prompt_tokens=10, completion_tokens=5, total_tokens=15
            )
            if len(sent) == 1:
                data["choices"][0]["message"]["content"] = encode(
                    dict(action={}, note="Remember")
                )
            elif len(sent) == 2:
                data["choices"][0]["message"]["content"] = encode(
                    dict(notebook=dict(op="append", text="Keep"))
                )
            return data

        self.post.side_effect = reply
        with self.assertRaisesRegex(SystemExit, "429"):
            self.cli(*self.router)
        usage = self.report()["usage"]
        self.assertEqual(usage["calls"], 3)
        self.assertEqual(usage["cost"], 0.0002)
        self.assertGreater(usage["reserved"], 0)
        with self.assertRaisesRegex(SystemExit, "budget stop"):
            self.cli(*self.router[:-1], "0.001", "--resume")
        self.assertEqual(len(sent), 3)
        for args in [
            [],
            ["--resume", "--input-price-limit", "2"],
            ["--resume", "--model", "other/model"],
        ]:
            with self.assertRaises(SystemExit):
                self.cli(*self.router, *args)
        self.cli(*self.router, "--resume")
        self.assertEqual(sent[2], sent[3])
        self.assertEqual(sent[3]["note"], "Remember")
        self.assertEqual(sent[3]["notebook_text"], "Keep")
        self.assertEqual(sent[3]["correction"]["attempt"], 2)
        report = self.report()
        self.assertTrue(report["success"])
        self.assertFalse(report["eligible"])
        self.assertEqual(report["usage"]["calls"], len(sent))
        self.assertEqual(report["usage"]["reserved"], usage["reserved"])
        failed, stopped, resumed = self.harbor.contexts
        self.assertEqual(failed.cost_usd, 0.0002)
        self.assertEqual(stopped.cost_usd, 0)
        self.assertEqual(stopped.metadata["calls"], 0)
        self.assertEqual(resumed.metadata["calls"], len(sent) - 3)
        self.assertEqual(resumed.metadata["reserved"], 0)
        for attr, field in (
            ("cost_usd", "cost"),
            ("n_input_tokens", "prompt_tokens"),
            ("n_output_tokens", "completion_tokens"),
        ):
            self.assertAlmostEqual(
                sum(getattr(c, attr) for c in self.harbor.contexts),
                report["usage"][field],
            )
        self.assertEqual(report["pairs"][0]["diagnostics"]["invalid"], 1)
        self.assertEqual(report["pairs"][0]["diagnostics"]["calls"], len(sent))
        ledger = self.root / "openrouter.sqlite3"
        db = sqlite3.connect(ledger)
        with db:
            db.execute("DELETE FROM calls WHERE status='http_429'")
        db.close()
        with self.assertRaisesRegex(SystemExit, "Missing OpenRouter calls"):
            self.cli(*self.router, "--resume")
        ledger.unlink()
        with self.assertRaisesRegex(SystemExit, "ledger"):
            self.cli(*self.router, "--resume")

    def test_interrupted_job_file_and_verified_recovery(self):
        self.harbor.interrupt = (1, 2)
        with self.assertRaisesRegex(SystemExit, "Interrupted"):
            self.cli()
        trial = load_checkpoint(self.root)["trials"][0]
        (self.root / "jobs" / trial["job"] / "result.json").write_text('{"stats":')
        self.cli("--resume")
        # Crash after a good job finished but before the host marked it verified.
        state = load_checkpoint(self.root)
        state["trials"][0]["verified"] = None
        save_checkpoint(self.root, state)
        (self.root / "report.json").unlink()
        self.cli("--resume")
        self.assertTrue(self.report()["success"])
        self.assertEqual(self.harbor.seeds, [1, 1])
        self.post.assert_not_called()

    def test_exhaustion_stays_closed(self):
        self.post.return_value = dict(
            choices=[dict(message=dict(content="not JSON"))],
            usage=dict(cost=0, prompt_tokens=10, completion_tokens=2, total_tokens=12),
        )
        for flags in [[], ["--resume"]]:
            with self.assertRaisesRegex(SystemExit, "10 attempts"):
                self.cli(*self.router, "--official", *flags)
        self.assertEqual(self.post.call_count, 10)
        self.assertEqual(self.harbor.seeds, [1001])
        self.assertEqual(self.report()["pairs"][0]["diagnostics"]["invalid"], 10)

    def test_replay_guard_and_exclusivity(self):
        self.harbor.interrupt = (1, 3)
        with self.assertRaisesRegex(SystemExit, "Interrupted"):
            self.cli("--agent", "offline")
        with (
            exclusive(self.root / "agent.lock"),
            self.assertRaisesRegex(SystemExit, "active"),
        ):
            self.cli("--agent", "offline", "--resume")
        state = load_checkpoint(self.root)
        state["trials"][0]["turns"][1]["view"] = "wrong"
        save_checkpoint(self.root, state)
        with self.assertRaisesRegex(SystemExit, "Divergent"):
            self.cli("--agent", "offline", "--resume")
        path = self.root / "checkpoint.json"
        path.write_text(path.read_text().replace("wrong", "edited"))
        with self.assertRaisesRegex(Invalid, "Damaged"):
            load_checkpoint(self.root)
