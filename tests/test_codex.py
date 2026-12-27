import json
import os
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from prem.codex import Codex, schema
from prem.league import Scenario
from prem.runner import ProviderFailure, lines, run, scripted


class CodexTests(unittest.TestCase):
    def test_subscription_session(self):
        finals = []

        def cli(args, **opts):
            self.assertFalse(
                {"OPENAI_API_KEY", "CODEX_API_KEY", "PREM_API_KEY"} & opts["env"].keys()
            )
            if args[1] == "login":
                return CompletedProcess(args, 0, "", "Logged in using ChatGPT")
            self.assertIn('forced_login_method="chatgpt"', args)
            self.assertIn("read-only", args)
            self.assertIn("example-model", args)
            self.assertIn("--ignore-user-config", args)
            self.assertIn("--ephemeral", args)
            self.assertIn("Manage Fulham", opts["input"])
            self.assertIn("over 2 matches", opts["input"])
            self.assertIn("include only `stop` and `hold`", opts["input"])
            self.assertNotIn("python play.py", opts["input"])
            payload = json.loads(opts["input"].split("\n\n")[-1])
            obs = payload["observation"]
            self.assertNotIn("seed", obs)
            self.assertEqual(
                json.loads(Path(opts["cwd"], "action.json").read_text()), schema(obs)
            )
            results = payload.get("notebook_results", [])
            empty = obs.get("week") == 1 and obs["phase"] == "prematch" and not results
            self.assertEqual(
                payload["notebook_text"], "" if empty else "Review pressing."
            )
            if obs["phase"] == "full_time":
                finals.append(obs)
                packet = dict(notebook=dict(op="done"))
            else:
                choice = scripted(obs)
                if obs["phase"] == "prematch":
                    choice["slots"] = {"GK": choice["xi"][0], "RB": None}
                if "stop" in choice:
                    choice.setdefault("formation", None)
                packet = dict(
                    action=choice, note="Review the next game.", notebook=None
                )
                if obs["phase"] == "prematch":
                    requests = (
                        [dict(op="append", text="Review pressing."), dict(op="reflect")]
                        if obs["week"] == 1
                        else [
                            dict(op="read"),
                            dict(op="report", opponent=finals[0]["opponent"]),
                        ]
                    )
                    if len(results) < len(requests):
                        operation = requests[len(results)]
                        packet = dict(
                            action=None,
                            note="",
                            notebook={
                                "week": None,
                                "opponent": None,
                                "text": None,
                                "find": None,
                                "offset": None,
                                "limit": None,
                                **operation,
                            },
                        )
                    elif obs["week"] == 2:
                        self.assertEqual(results[0]["text"], "Review pressing.")
                        self.assertEqual(results[1]["report"], finals[0])
                else:
                    self.assertNotIn("notebook_results", payload)
            message = json.dumps(packet)
            events = [
                dict(
                    type="item.completed", item=dict(type="reasoning", text="Rotate.")
                ),
                dict(
                    type="item.completed", item=dict(type="agent_message", text=message)
                ),
                dict(
                    type="turn.completed",
                    usage=dict(
                        input_tokens=60, output_tokens=20, cached_input_tokens=20
                    ),
                ),
            ]
            return CompletedProcess(args, 0, "\n".join(map(json.dumps, events)), "")

        with (
            patch.dict(os.environ, OPENAI_API_KEY="ignored", CODEX_API_KEY="ignored"),
            patch("prem.codex.subprocess.run", cli),
            TemporaryDirectory() as root,
        ):
            result = run(
                Scenario(preset="smoke"), "codex", Codex("example-model"), root
            )
            self.assertTrue(result["complete"])
            kept = lines(Path(root) / result["run"] / "trace.jsonl")
            self.assertEqual(
                {e["reasoning"] for e in kept if e["event"] == "reply"}, {"Rotate."}
            )
            self.assertEqual(result["invalid"], 0)
            self.assertEqual(result["calls"], result["decisions"] + 5)
            self.assertEqual(result["tokens"], 80 * result["calls"])

    def test_no_api_fallback(self):
        with patch(
            "prem.codex.invoke",
            return_value=CompletedProcess([], 0, "Logged in using an API key", ""),
        ) as cli:
            with self.assertRaises(ProviderFailure):
                Codex()({}, None)
            self.assertEqual(cli.call_count, 1)

    def test_schema_is_phase_specific(self):
        from prem.league import League

        league = League(Scenario(budget=12))
        obs = league.observe()
        self.assertNotIn("notebook", schema(obs, action_required=True)["properties"])
        tools = schema(obs)["properties"]["notebook"]["anyOf"][0]["properties"]
        self.assertTrue({"week", "opponent"} <= tools.keys())
        self.assertIn("report", tools["op"]["enum"])
        props = schema(obs)["properties"]["action"]["anyOf"][0]["properties"]
        self.assertIn("slots", props)
        self.assertEqual(props["sign"]["anyOf"][0]["enum"], [obs["market"][0]["id"]])
        live = league.submit_matchweek(scripted(obs))
        hold, change = schema(live)["properties"]["action"]["anyOf"][0]["anyOf"]
        self.assertEqual(set(hold["required"]), {"stop", "hold"})
        self.assertNotIn("hold", change["properties"])
        self.assertEqual(change["properties"]["stop"]["enum"], [live["stop"]])
