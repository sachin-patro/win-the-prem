"""Offline tests for the optional Harbor task. No Harbor or Docker dependency."""

import json
import os
import tomllib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from harbor_prem.__main__ import (
    ENGINE,
    TEMPLATE,
    VERIFIER,
    build,
    configure_openrouter_tls,
    main,
)
from harbor_prem.episode import create_server
from harbor_prem.verify import BadJournal, verify
from prem.league import Scenario
from prem.runner import encode, read, scripted


class HarborTests(unittest.TestCase):
    def test_openrouter_tls_preserves_operator_settings(self):
        with patch("ssl.get_default_verify_paths") as discover:
            for configured in [
                {"SSL_CERT_FILE": "/private/ca.pem"},
                {"SSL_CERT_DIR": "/private/certs"},
            ]:
                env = configured.copy()
                configure_openrouter_tls(env)
                self.assertEqual(env, configured)
            discover.assert_not_called()

    def test_openrouter_tls_without_default_bundle(self):
        with patch("ssl.get_default_verify_paths") as discover:
            discover.return_value = SimpleNamespace(cafile=None, capath="/system/certs")
            env = {}
            configure_openrouter_tls(env)
            self.assertEqual(env, {"SSL_CERT_DIR": "/system/certs"})

            discover.return_value = SimpleNamespace(cafile=None, capath=None)
            bundle = SimpleNamespace(where=lambda: "/certifi/ca.pem")
            for module, expected in [
                (bundle, {"SSL_CERT_FILE": "/certifi/ca.pem"}),
                (None, {}),
            ]:
                with patch.dict("sys.modules", certifi=module):
                    env = {}
                    configure_openrouter_tls(env)
                    self.assertEqual(env, expected)

    def test_codex_launcher_uses_host_subscription_agent(self):
        keys = dict(
            OPENAI_API_KEY="unused",
            CODEX_API_KEY="unused",
            PREM_API_KEY="unused",
            OPENROUTER_API_KEY="unused",
        )
        with (
            TemporaryDirectory() as temp,
            patch(
                "sys.argv", ["harbor_prem", "--agent", "codex", "--model", "example"]
            ),
            patch.dict(os.environ, keys),
            patch("harbor_prem.__main__.mkdtemp", return_value=temp),
            patch("harbor_prem.__main__.subprocess.run") as launch,
        ):
            # Simulate Harbor returning a successful process with a failed trial.
            def failed(cmd, **kwargs):
                job = Path(temp) / "jobs" / cmd[cmd.index("--job-name") + 1]
                job.mkdir(parents=True)
                (job / "result.json").write_text('{"stats":{"n_errored_trials":1}}')

            launch.side_effect = failed
            with self.assertRaisesRegex(SystemExit, "Harbor trial failed"):
                main()
            cmd = launch.call_args.args[0]
            self.assertEqual(
                cmd[cmd.index("--agent") + 1], "harbor_prem.agent:SubscriptionAgent"
            )
            self.assertEqual(cmd[cmd.index("-m") + 1], "example")
            self.assertFalse(keys.keys() & launch.call_args.kwargs["env"].keys())

    def test_openrouter_launcher_keeps_key_on_host(self):
        key = "not-a-real-key"
        with (
            TemporaryDirectory() as temp,
            patch(
                "sys.argv",
                [
                    "harbor_prem",
                    "--agent",
                    "openrouter",
                    "--model",
                    "example/cheap",
                    "--max-cost-usd",
                    "0.25",
                ],
            ),
            patch.dict(os.environ, OPENROUTER_API_KEY=key, PREM_API_KEY="unused"),
            patch(
                "ssl.get_default_verify_paths",
                return_value=SimpleNamespace(cafile="/system/ca.pem"),
            ),
            patch("harbor_prem.__main__.mkdtemp", return_value=temp),
            patch("harbor_prem.__main__.subprocess.run") as launch,
        ):
            os.environ.pop("SSL_CERT_FILE", None)
            os.environ.pop("SSL_CERT_DIR", None)
            with self.assertRaisesRegex(SystemExit, "Missing Harbor job result"):
                main()
            cmd = launch.call_args.args[0]
            env = launch.call_args.kwargs["env"]
            self.assertIn("harbor_prem.agent:OpenRouterAgent", cmd)
            self.assertEqual(cmd[cmd.index("-m") + 1], "openrouter/example/cheap")
            self.assertNotIn(key, " ".join(cmd))
            self.assertNotIn("PREM_API_KEY", env)
            self.assertEqual(env["OPENROUTER_API_KEY"], key)
            self.assertEqual(env["SSL_CERT_FILE"], "/system/ca.pem")
            self.assertNotIn("SSL_CERT_FILE", os.environ)
            config = json.loads(env["PREM_OPENROUTER_CONFIG"])
            self.assertEqual(config["max_cost_usd"], "0.25")
            self.assertEqual(config["model"], "example/cheap")
            for file in Path(temp).rglob("*"):
                if file.is_file():
                    self.assertNotIn(key.encode(), file.read_bytes())

    def test_task_contents(self):
        repo = Path(__file__).resolve().parents[1]
        for roster in ("2026-27", "simulated"):
            with self.subTest(roster=roster), TemporaryDirectory() as temp:
                sc = Scenario(club="MUN", seed=42, roster=roster, preset="thin")
                task = build(Path(temp), sc, "Example")
                source, verifier = task / "environment", task / "tests"
                version = tomllib.loads((task / "task.toml").read_text())["task"][
                    "version"
                ]
                self.assertEqual(version, "8.0.0")
                self.assertEqual(
                    read(source / "settings.json"),
                    dict(scenario=sc.manifest()["settings"], label="Example"),
                )
                self.assertNotIn("settings.json", (source / "Dockerfile").read_text())
                self.assertIn(
                    "network_mode: none", (verifier / "docker-compose.yaml").read_text()
                )
                notices = {"LICENSE", "THIRD_PARTY_NOTICES.md"}
                for name in notices:
                    for folder in (task, source, verifier):
                        self.assertEqual(
                            (folder / name).read_bytes(), (repo / name).read_bytes()
                        )

                shared = {"settings.json", "harbor_prem/protocol.py", *notices}
                shared.update(f"prem/{name}" for name in ENGINE)
                if roster == "2026-27":
                    shared.update(
                        "prem/data/" + name
                        for name in (
                            "2026-27-ages.csv",
                            "2026-27-fixtures.csv",
                            "2026-27-gw16.csv",
                            "fc27.csv",
                            "positions.csv",
                        )
                    )
                for name in shared:
                    self.assertEqual(
                        (source / name).read_bytes(),
                        (verifier / name).read_bytes(),
                        name,
                    )
                expected = (
                    set(TEMPLATE)
                    | notices
                    | {
                        "environment/episode.py",
                        "tests/verify.py",
                        "environment/ACTIONS.md",
                        "environment/GLOSSARY.md",
                        "environment/RULES.md",
                    }
                )
                for folder in ("environment", "tests"):
                    expected.update(f"{folder}/{name}" for name in shared)
                expected.update(f"tests/prem/{name}" for name in VERIFIER)
                self.assertEqual(
                    {
                        f.relative_to(task).as_posix()
                        for f in task.rglob("*")
                        if f.is_file()
                    },
                    expected,
                )
                self.assertFalse((source / "prem/web").exists())
                self.assertTrue((verifier / "prem/web/archivo-LICENSE.txt").is_file())
                self.assertTrue((verifier / "prem/web/replay.js").is_file())
                for folder in (source, verifier):
                    self.assertFalse((folder / "prem/snapshots").exists())
                    for name in (
                        "codex",
                        "openrouter",
                        "crests",
                        "audit",
                        "calibration",
                    ):
                        self.assertFalse((folder / f"prem/{name}.py").exists())

    def test_episode_and_independent_verifier(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            settings = {
                "scenario": dict(club="CHE", roster="2026-27", preset="smoke"),
                "label": "Test",
            }
            source = root / "evidence"
            with create_server(settings, source, ("127.0.0.1", 0)) as server:
                url = f"http://127.0.0.1:{server.server_port}"

                def play(packet=None):
                    body = encode(packet).encode() if packet else None
                    path = "/submit" if packet else "/observe"
                    with urlopen(url + path, body, timeout=5) as response:
                        return json.load(response)

                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    page = "First page" + (" extra notes" * 3000)
                    start = play()
                    self.assertNotIn("seed", encode(start))
                    self.assertEqual(start["notebook_text"], "")
                    self.assertEqual(start["observation"]["phase"], "window")
                    window = dict(turn=1, action=dict(week=1, enter=False))
                    start = play(window)
                    plan = scripted(start["observation"])
                    bad = dict(turn=2, action=dict(plan, formation="4-3-3"))
                    retry = play(bad)
                    error = retry["correction"]["error"]
                    self.assertIn("M (5/3)", error)
                    self.assertIn("#3 Cole Palmer", error)
                    self.assertNotIn("P244851", error)
                    self.assertEqual(start["observation"], retry["observation"])
                    with self.assertRaises(HTTPError) as stale:
                        play(bad)
                    stale.exception.close()
                    self.assertEqual(stale.exception.code, 409)
                    self.assertEqual(play(), retry)
                    for turn in range(3, 11):
                        view = play(dict(turn=turn, action={"week": turn - 1}))
                        self.assertEqual(view["observation"], start["observation"])
                        self.assertEqual(view["correction"]["attempt"], turn)
                        self.assertEqual(
                            view["correction"]["previous_action"], {"week": turn - 1}
                        )
                    self.assertEqual(len(start["observation"]["remaining_fixtures"]), 2)
                    final = None
                    while not view["done"]:
                        obs = view["observation"]
                        if view["turn"] > 11:
                            self.assertEqual(view["notebook_text"], page)
                        if obs["phase"] == "full_time":
                            final = obs
                            view = play(
                                dict(turn=view["turn"], notebook=dict(op="done"))
                            )
                            continue
                        if obs.get("week") == 2:
                            view = play(
                                dict(
                                    turn=view["turn"],
                                    notebook=dict(op="report", week=1),
                                )
                            )
                            self.assertEqual(
                                view["notebook_results"][0]["report"], final
                            )
                        action = scripted(obs)
                        if view["turn"] == 11:
                            action["slots"] = {"RB": "4"}
                            view = play(
                                dict(
                                    turn=11,
                                    notebook=dict(op="append", text=page),
                                )
                            )
                            self.assertEqual(view["correction"]["attempt"], 10)
                            self.assertEqual(view["observation"], start["observation"])
                            self.assertEqual(view["notebook_results"][0]["version"], 1)
                            # Request excerpts so all five receipts fit together.
                            for operation in [
                                dict(op="read", limit=10),
                                dict(op="read", offset=10, limit=10),
                                dict(op="search", find="notes", limit=5),
                                dict(op="reflect"),
                            ]:
                                view = play(dict(turn=view["turn"], notebook=operation))
                                self.assertEqual(view["notebook_text"], page)
                            self.assertEqual(view["correction"]["attempt"], 10)
                            self.assertEqual(len(view["notebook_results"]), 5)
                        elif view["turn"] == 17:
                            self.assertNotIn("notebook_results", view)
                            view = play(dict(turn=17, notebook=dict(op="read")))
                            self.assertEqual(view["notebook_results"][0]["text"], page)
                        view = play(
                            dict(
                                turn=view["turn"],
                                action=action,
                                cost=0.001,
                                latency_ms=400,
                            )
                        )
                finally:
                    server.shutdown()
                    thread.join()
            output = root / "study"
            # A tenth-attempt submission is as legal as any other.
            self.assertEqual(verify(settings, source, output), {"completed": 1})
            report = read(output / "report.json")
            self.assertIsNone(report["pairs"][0]["delta"])
            self.assertTrue((output / "replay.html").is_file())
            result = source / report["pairs"][0]["candidate"] / "result.json"
            self.assertEqual(read(result)["cost"], 0.001)
            self.assertEqual(read(result)["latency_ms"], 400)
            original = result.read_bytes()
            self.assertEqual(read(result)["invalid"], 9)
            self.assertEqual(
                read(result)["first_attempt_valid"],
                read(result)["assigned_decisions"] - 1,
            )
            result.write_text("{}")
            with self.assertRaisesRegex(BadJournal, "Replay mismatch"):
                verify(settings, source, root / "forged")
            result.write_bytes(original)
            journal = source / "attempts.jsonl"
            journal.write_text(journal.read_text().splitlines()[0] + "\n")
            with self.assertRaisesRegex(ValueError, "Missing or reordered"):
                verify(settings, source, root / "incomplete")
