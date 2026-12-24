"""Offline tests for the optional Harbor task. No Harbor or Docker dependency."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from harbor_prem.__main__ import build, main
from harbor_prem.episode import create_server
from harbor_prem.verify import BadJournal, verify
from prem.league import Scenario
from prem.runner import encode, read, scripted


class HarborTests(unittest.TestCase):
    def test_codex_launcher_uses_host_subscription_agent(self):
        keys = dict(
            OPENAI_API_KEY="unused", CODEX_API_KEY="unused", PREM_API_KEY="unused"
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
            job = Path(temp) / "jobs" / "job"
            job.mkdir(parents=True)
            (job / "result.json").write_text('{"stats":{"n_errored_trials":1}}')
            with self.assertRaisesRegex(SystemExit, "Harbor trial failed"):
                main()
            cmd = launch.call_args.args[0]
            self.assertEqual(
                cmd[cmd.index("--agent") + 1], "harbor_prem.agent:SubscriptionAgent"
            )
            self.assertEqual(cmd[cmd.index("-m") + 1], "example")
            self.assertFalse(keys.keys() & launch.call_args.kwargs["env"].keys())

    def test_task(self):
        with TemporaryDirectory() as temp:
            sc = Scenario(club="MUN", seed=42, roster="2026-27", preset="thin")
            task = build(Path(temp), sc, "Example")
            source, verifier = task / "environment", task / "tests"
            self.assertEqual(
                read(source / "settings.json"), read(verifier / "settings.json")
            )
            self.assertEqual(
                read(source / "settings.json")["scenario"], sc.manifest()["settings"]
            )
            for file in ("prem/league.py", "prem/data/fc27.csv", "prem/web/replay.js"):
                self.assertEqual(
                    (source / file).read_bytes(), (verifier / file).read_bytes()
                )
            self.assertNotIn("settings.json", (source / "Dockerfile").read_text())
            self.assertIn(
                "network_mode: none", (verifier / "docker-compose.yaml").read_text()
            )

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
                    start = play()
                    self.assertNotIn("seed", encode(start))
                    bad = dict(turn=1, action={})
                    retry = play(bad)
                    self.assertTrue(retry["correction"])
                    self.assertEqual(start["observation"], retry["observation"])
                    with self.assertRaises(HTTPError) as stale:
                        play(bad)
                    stale.exception.close()
                    self.assertEqual(stale.exception.code, 409)
                    self.assertEqual(play(), retry)
                    view = play(dict(turn=2, action={}))
                    while not view["done"]:
                        view = play(
                            dict(
                                turn=view["turn"], action=scripted(view["observation"])
                            )
                        )
                finally:
                    server.shutdown()
                    thread.join()
            output = root / "study"
            # One fallback among two weeks of decisions exceeds the 5% allowance.
            self.assertEqual(verify(settings, source, output), {"completed": 0})
            report = read(output / "report.json")
            self.assertIsNone(report["pairs"][0]["delta"])
            self.assertTrue((output / "replay.html").is_file())
            result = source / report["pairs"][0]["candidate"] / "result.json"
            original = result.read_bytes()
            self.assertEqual(read(result)["fallbacks"], 1)
            result.write_text("{}")
            with self.assertRaisesRegex(BadJournal, "Replay mismatch"):
                verify(settings, source, root / "forged")
            result.write_bytes(original)
            journal = source / "attempts.jsonl"
            journal.write_text(journal.read_text().splitlines()[0] + "\n")
            with self.assertRaisesRegex(ValueError, "Missing or reordered"):
                verify(settings, source, root / "incomplete")
