"""Offline notebook acceptance checks against real match decisions."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.football import Invalid
from prem.league import Scenario
from prem.model import Model, fake_client
from prem.notebook import DOCUMENT, JOURNAL, ON_DEMAND_POLICY, POLICY, execute
from prem.runner import encode, lines, read, replay, run, save
from prem.study import check_protocol, paired
from prem.viewer import season


def tool(op, **params):
    raw = encode(dict(notebook=dict(op=op, **params)))
    return dict(choices=[dict(message=dict(content=raw))], usage=dict(total_tokens=17))


def reply(body, **changes):
    data = fake_client(body)
    message = data["choices"][0]["message"]
    message["content"] = encode(dict(json.loads(message["content"]), **changes))
    return data


class NotebookTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_persistent_notebook_after_resume_and_identical_football(self):
        sc = Scenario()
        text = "## Week 20 vs Chelsea\nUp 2-0. Keep an outlet. Revisit in week 30.\nRoute: wide"
        paused_once = False
        week_30_calls = 0
        saved = ""

        def client(body):
            nonlocal paused_once, week_30_calls, saved
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            results = state.get("notebook_results", [])
            self.assertNotIn("seed", encode(state))
            if not results:
                self.assertNotIn("notebook_results", state)
            if obs.get("week") == 1:
                saved = ""
            self.assertEqual(state["notebook_text"], saved)
            if obs.get("stop") == "20-FUL-CHE@60":
                if not results:
                    saved = text
                    return tool("append", text=text)
                self.assertEqual(results[0]["version"], 1)
                self.assertNotIn("text", results[0])
            if obs.get("week") == 21 and not paused_once:
                paused_once = True
                raise KeyboardInterrupt
            if obs.get("week") == 30:
                week_30_calls += 1
                self.assertFalse(results)
                route = state["notebook_text"].split("Route: ")[1]
                action = json.loads(
                    fake_client(body)["choices"][0]["message"]["content"]
                )["action"]
                return reply(body, action=dict(action, route=route))
            return fake_client(body)

        paused = run(sc, "fake", Model(client=client), self.root)
        self.assertEqual(paused["failure_type"], "interrupted")
        folder = self.root / paused["run"]
        self.assertEqual((folder / DOCUMENT).read_text(), text)
        manager = Model(client=client)
        result = run(sc, "fake", manager, self.root, resume=True)
        self.assertTrue(result["complete"])
        self.assertEqual(week_30_calls, 1)
        self.assertEqual(result["calls"], result["attempts"] + 2)
        self.assertEqual(result["tokens"], 17)
        (append,) = lines(folder / JOURNAL)
        self.assertEqual(
            (append["week"], append["minute"], append["opponent"]), (20, 60, "CHE")
        )
        self.assertTrue(replay(folder).done)
        plain = run(sc, "fake", Model(), self.root / "plain")
        plain_folder = self.root / "plain" / plain["run"]
        self.assertEqual(
            (folder / "matches.jsonl").read_bytes(),
            (plain_folder / "matches.jsonl").read_bytes(),
        )
        self.assertEqual(result["table"], plain["table"])
        self.assertEqual(plain["calls"], plain["decisions"])
        self.assertEqual((plain_folder / JOURNAL).read_bytes(), b"")
        other = run(Scenario(seed=2), "fake", manager, self.root, limit=1)
        self.assertEqual((self.root / other["run"] / DOCUMENT).read_text(), "")

    def test_interrupted_edit_and_retry_do_not_duplicate(self):
        sc = Scenario(preset="smoke")
        original = "# Tactics\n" + "⚽" * 300
        revised = original.replace("Tactics", "Old plan")

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            results = state.get("notebook_results", [])
            if obs.get("week") == 1:
                if not results:
                    return tool("append", text=original)
                if not state["correction"]:
                    return reply(body, action={}, note="Retry")
                raise KeyboardInterrupt
            return fake_client(body)

        paused = run(sc, "model", Model(client=client), self.root)
        folder = self.root / paused["run"]
        self.assertEqual(paused["invalid"], 1)
        self.assertEqual(paused["decisions"], 0)
        self.assertFalse(replay(folder).done)
        with (folder / JOURNAL).open("ab") as stream:
            stream.write(b'{"torn":')
        (folder / DOCUMENT).write_text("stale projection")

        def resume(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            results = state.get("notebook_results", [])
            if obs.get("week") == 1:
                self.assertEqual(state["notebook_text"], original)
                self.assertEqual(state["note"], "Retry")
                self.assertEqual(state["correction"]["attempt"], 2)
                self.assertEqual(len(results), 1)
                self.assertEqual((folder / DOCUMENT).read_text(), original)
            elif obs.get("week") == 2:
                if not results:
                    return tool("read", offset=2, limit=7)
                self.assertEqual(results[0]["text"], "Tactics")
                if len(results) == 1:
                    return tool("replace", find="Tactics", text="Old plan")
                self.assertEqual(results[1]["version"], 2)
                self.assertEqual(state["notebook_text"], revised)
            else:
                self.assertNotIn("notebook_results", state)
            return fake_client(body)

        result = run(sc, "model", Model(client=resume), self.root, resume=True)
        self.assertTrue(result["complete"])
        self.assertEqual((folder / DOCUMENT).read_text(), revised)
        events = list(lines(folder / JOURNAL))
        self.assertEqual([e["result"]["version"] for e in events], [1, 1, 2])
        shown = season(folder)
        self.assertEqual(shown["notebooks"], ["", original, revised])
        first, second = shown["weeks"]
        self.assertNotIn("Old plan", encode(first))
        for week, (before, after), expected in (
            (first, (0, 1), events[:1]),
            (second, (1, 2), events[1:]),
        ):
            visit = week["decisions"][0]["notebook"]
            self.assertEqual((visit["before"], visit["after"]), (before, after))
            self.assertEqual(
                visit["events"],
                [dict(request=e["request"], result=e["result"]) for e in expected],
            )
        self.assertTrue(replay(folder).done)
        self.assertEqual(events, list(lines(folder / JOURNAL)))
        events[1]["result"]["text"] = "forged"
        (folder / JOURNAL).write_text("".join(encode(e) + "\n" for e in events))
        with self.assertRaisesRegex(Invalid, "Divergent notebook"):
            replay(folder)

    def test_optional_reflection_including_last_game(self):
        sc = Scenario(preset="smoke", control="prematch")
        finals = []

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            if obs["phase"] == "full_time":
                self.assertEqual(
                    set(obs),
                    {
                        "week",
                        "fixture",
                        "minute",
                        "phase",
                        "opponent",
                        "score",
                        "totals",
                        "home",
                        "team",
                        "club",
                        "starting",
                        "players",
                        "events",
                    },
                )
                if not state.get("notebook_results"):
                    finals.append(obs)
                    return tool(
                        "append", text=f"Week {obs['week']} ended {obs['score']}\n"
                    )
                return tool("done")
            if not state.get("notebook_results"):
                return tool("reflect")
            return fake_client(body)

        result = run(sc, "fake", Model(client=client), self.root)
        self.assertTrue(result["complete"])
        self.assertEqual((result["attempts"], result["calls"]), (2, 8))
        folder = self.root / result["run"]
        self.assertTrue(replay(folder).done)
        weeks = season(folder)["weeks"]
        self.assertEqual(len(finals), 2)
        for final, week in zip(finals, weeks, strict=True):
            self.assertEqual(
                final["score"],
                week["game"]["score"]
                if week["game"]["home"] == "FUL"
                else week["game"]["score"][::-1],
            )
            review = week["decisions"][-1]["review"]
            self.assertEqual(review["events"][0]["request"]["op"], "append")
            self.assertEqual(review["after"], review["before"] + 1)
        self.assertEqual(
            run(sc, "fake", Model(client=client), self.root, resume=True), result
        )
        self.assertEqual(len(finals), 2)

    def test_resume_final_reflection_after_a_write(self):
        sc = Scenario(preset="single")

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            if obs["phase"] == "full_time":
                if not state.get("notebook_results"):
                    return tool("append", text="Season review")
                raise KeyboardInterrupt
            if obs["phase"] == "prematch" and not state.get("notebook_results"):
                return tool("reflect")
            return fake_client(body)

        paused = run(sc, "fake", Model(client=client), self.root)
        self.assertEqual(paused["failure_type"], "interrupted")

        def finish(body):
            state = json.loads(body["messages"][-1]["content"])
            self.assertEqual(state["observation"]["phase"], "full_time")
            self.assertEqual(state["notebook_text"], "Season review")
            self.assertEqual(state["notebook_results"][0]["version"], 1)
            return tool("done")

        result = run(sc, "fake", Model(client=finish), self.root, resume=True)
        self.assertEqual(result["table"], paused["table"])
        self.assertEqual(result["calls"], paused["calls"] + 1)
        folder = self.root / result["run"]
        self.assertEqual((folder / DOCUMENT).read_text(), "Season review")
        self.assertTrue(replay(folder).done)

    def test_scoped_markdown_and_bounds(self):
        text = "a" * 40000
        for invalid in [
            {"op": "read", "path": "../manifest.json"},
            {"op": "shell"},
            {"op": "read", "offset": False},
            {"op": "append", "text": None},
            {"op": "read", "limit": 0},
            {"op": "write", "text": "\ud800"},
            {"op": "replace", "find": "a", "text": ""},
            {"op": "done"},
            None,
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(Invalid):
                execute(text, invalid, False)
        self.assertEqual(
            execute(text, dict(op="write", text="# Fresh"), False)[0], "# Fresh"
        )
        self.assertEqual(
            execute(text, dict(op="search", find="missing"), False)[1]["offset"], -1
        )

    def test_free_form_edits_and_replay_of_old_bounds(self):
        passage = "x" * 5000
        text = "Notes\n" + passage + "!"
        for op in [dict(op="write", text=text), dict(op="append", text=text)]:
            self.assertEqual(execute("", op, False)[0], text)
            with self.assertRaisesRegex(Invalid, "2048"):
                execute("", op, False, policy=ON_DEMAND_POLICY)
        self.assertEqual(
            execute(text, dict(op="search", find=passage, limit=5000), False)[1][
                "text"
            ],
            passage,
        )
        self.assertEqual(
            execute(text, dict(op="replace", find=passage, text="y" * 40000), False)[0],
            "Notes\n" + "y" * 40000 + "!",
        )
        with self.assertRaisesRegex(Invalid, "32768"):
            execute(
                "a" * 32768, dict(op="append", text="!"), False, policy=ON_DEMAND_POLICY
            )

    def test_large_requested_results_drop_out_of_context_but_not_the_notebook(self):
        text = "⚽" * 40000

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            if state["observation"]["phase"] != "prematch":
                self.assertEqual(state["notebook_text"], text)
                self.assertNotIn("notebook_results", state)
                return fake_client(body)
            results = state.get("notebook_results", [])
            if not results:
                return tool("write", text=text)
            self.assertEqual(state["notebook_text"], text)
            if results[-1]["op"] == "write":
                return tool("read")
            if results[-1]["offset"] == 0:
                return tool("read", offset=1)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["text"], text[1:])
            return fake_client(body)

        result = run(Scenario(preset="single"), "fake", Model(client=client), self.root)
        self.assertTrue(result["complete"])
        folder = self.root / result["run"]
        self.assertEqual(list(lines(folder / JOURNAL))[1]["result"]["text"], text)
        self.assertTrue(replay(folder).done)

    def test_shared_allowance_keeps_a_football_turn_and_survives_resume(self):
        sc = Scenario(preset="smoke", control="prematch")
        seen = []

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            status = state["notebook_status"]
            if status["remaining"]:
                return tool("append", text=str(status["remaining"]))
            self.assertTrue(status["action_required"])
            seen.append(state)
            if len(seen) == 1:
                raise KeyboardInterrupt
            return fake_client(body)

        partial = run(sc, "fake", Model(client=client), self.root)
        self.assertEqual(partial["failure_type"], "interrupted")
        result = run(sc, "fake", Model(client=client), self.root, resume=True)
        self.assertTrue(result["complete"])
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(len(seen[1]["notebook_results"]), 16)
        # Week 1 released nine unused attempts, all spent on edits in week 2.
        self.assertEqual(len(seen[2]["notebook_results"]), 9)
        self.assertEqual(
            seen[2]["notebook_text"],
            "".join(str(i) for n in (16, 9) for i in range(n, 0, -1)),
        )
        self.assertEqual((result["invalid"], result["attempts"]), (0, 2))
        self.assertEqual(result["calls"], 16 + 9 + 2 + 1)
        self.assertTrue(replay(self.root / result["run"]).done)

    def test_resuming_at_kickoff_does_not_reopen_previous_reflection(self):
        sc = Scenario(preset="smoke", control="prematch")
        finals = []

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            if obs["phase"] == "full_time":
                finals.append(obs)
                return tool("done")
            if obs["week"] == 1:
                return (
                    fake_client(body)
                    if state.get("notebook_results")
                    else tool("reflect")
                )
            if not state.get("notebook_results"):
                return tool("report", week=1)
            self.assertEqual(state["notebook_results"][0]["report"], finals[0])
            raise KeyboardInterrupt

        first = run(sc, "fake", Model(client=client), self.root)
        self.assertEqual(first["failure_type"], "interrupted")
        result = run(sc, "fake", Model(), self.root, resume=True)
        self.assertTrue(result["complete"])
        self.assertEqual(result["calls"], first["calls"] + 1)
        self.assertTrue(replay(self.root / result["run"]).done)

    def test_reflection_loop_closes_and_play_continues(self):
        sc = Scenario(preset="smoke")

        def client(body):
            state = json.loads(body["messages"][-1]["content"])
            obs = state["observation"]
            if obs["phase"] == "full_time":
                return tool("read")
            if obs.get("week") == 1 and not state.get("notebook_results"):
                return tool("reflect")
            if obs.get("week") == 2:
                self.assertGreater(state["notebook_status"]["remaining"], 0)
                self.assertNotIn("notebook_results", state)
            return fake_client(body)

        result = run(sc, "fake", Model(client=client), self.root)
        self.assertTrue(result["complete"])
        self.assertEqual(result["calls"], result["attempts"] + 11)
        self.assertTrue(replay(self.root / result["run"]).done)

    def test_exhaustion_and_protocol_guard(self):
        sc = Scenario(preset="single")
        result = run(
            sc, "fake", Model(client=lambda body: tool("read", path="seed")), self.root
        )
        self.assertEqual(result["failure_type"], "attempts_exhausted")
        self.assertEqual(
            (result["invalid"], result["attempts"], result["calls"]), (10, 10, 20)
        )
        self.assertTrue(
            all(
                "error" in e["result"]
                for e in lines(self.root / result["run"] / JOURNAL)
            )
        )
        self.assertEqual(result, run(sc, "fake", Model(), self.root, resume=True))
        base = run(sc, root=self.root)
        path = self.root / result["run"] / "manifest.json"
        info = read(path)
        save(self.root / "report.json", dict(pairs=[dict(candidate=result["run"])]))
        for policy in (None, ON_DEMAND_POLICY, dict(POLICY, season_calls=500)):
            if policy:
                info["controller"]["memory"] = policy
            else:
                del info["controller"]["memory"]
            save(path, info)
            with self.assertRaisesRegex(Invalid, "memory policy"):
                check_protocol(self.root)
            with self.assertRaisesRegex(Invalid, "memory policy"):
                paired(self.root, [(result["run"], base["run"])])
