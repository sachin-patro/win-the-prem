import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.decisions import scripted
from prem.league import Scenario
from prem.model import MAX_REASON, Model
from prem.runner import lines, replay, run
from prem.trace import TRACE, reply


class Reasoning(Model):
    """A model that reflects after the match and fumbles its first answer."""

    def __init__(self):
        super().__init__("offline", client=self.answer)
        self.states = []

    def answer(self, body):
        state = json.loads(body["messages"][-1]["content"])
        self.states.append(state)
        obs = state["observation"]
        if len(self.states) == 1:
            content = "not json"
        elif len(self.states) == 2:
            content = json.dumps(dict(notebook=dict(op="reflect")))
        elif obs["phase"] == "full_time":
            content = json.dumps(dict(notebook=dict(op="done")))
        else:
            content = json.dumps(dict(action=scripted(obs), reason="Fresh legs."))
        message = dict(content=content, reasoning=f"Thought {len(self.states)}")
        return dict(model="example/dated", choices=[dict(message=message)])


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))

    def test_every_reply_is_kept_and_never_returned(self):
        model = Reasoning()
        result = run(Scenario(preset="single"), "model", model, self.root)
        folder = self.root / result["run"]
        self.assertTrue(result["complete"])
        replay(folder)

        first, *replies, last = lines(folder / TRACE)
        self.assertEqual((first["event"], last["event"]), ("started", "finished"))
        for event in (first, *replies, last):
            self.assertIsNotNone(datetime.fromisoformat(event["at"]).tzinfo)
        self.assertEqual(
            [r["reasoning"] for r in replies],
            [f"Thought {i + 1}" for i in range(len(model.states))],
        )
        # The rejected answer, the notebook request and the action share a decision.
        self.assertEqual([r["decision"] for r in replies[:4]], [1, 1, 1, 2])
        self.assertEqual(replies[0]["answer"], "not json")
        self.assertEqual(replies[0]["model"], "example/dated")
        rows = list(lines(folder / "decisions.jsonl"))
        self.assertEqual(replies[-1]["phase"], "full_time")
        self.assertEqual(replies[-1]["decision"], len(rows))
        self.assertEqual({r["reason"] for r in rows}, {"Fresh legs."})
        for state in model.states:
            self.assertNotIn("Fresh legs.", json.dumps(state))
            self.assertNotIn("Thought", json.dumps(state))

    def test_resume_keeps_the_first_date(self):
        scenario = Scenario(preset="single")
        result = run(scenario, "model", Model(), self.root, limit=1)
        path = self.root / result["run"] / TRACE
        started = next(lines(path))
        with path.open("a") as f:
            f.write('{"torn')
        run(scenario, "model", Model(), self.root, resume=True)
        events = list(lines(path))
        self.assertEqual(events[0], started)
        self.assertEqual(
            [e["event"] for e in events if e["event"] != "reply"],
            ["started", "stopped", "resumed", "finished"],
        )

    def test_provider_reasoning_shapes(self):
        cases = [
            ({"reasoning": "a"}, "a"),
            ({"reasoning_content": "b"}, "b"),
            (
                {"reasoning_details": [{"summary": "c"}, {"text": "d"}, {"data": "x"}]},
                "c\n\nd",
            ),
            (
                {"reasoning_details": [{"type": "reasoning.encrypted", "data": "x"}]},
                None,
            ),
            ({"reasoning": None}, None),
            ({}, None),
        ]
        for message, expected in cases:
            with self.subTest(message=message):
                data = dict(choices=[dict(message=dict(message, content="{}"))])
                self.assertEqual(reply(data)["reasoning"], expected)

    def test_reason_never_rejects_an_answer(self):
        model = Model()
        for reason, kept in [("x" * 900, "x" * MAX_REASON), (7, ""), (None, "")]:
            raw = json.dumps(dict(action={}, reason=reason))
            self.assertEqual(model.parse(raw), {})
            self.assertEqual(model.reason, kept)
        model.parse('{"action":{},"reason":"kept"}')
        model.parse('{"action":{}}')
        self.assertEqual(model.reason, "")


if __name__ == "__main__":
    unittest.main()
