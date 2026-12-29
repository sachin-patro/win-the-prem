import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from harbor_prem.__main__ import build
from prem.brief import DOCS, REFERENCES, REPLY, WORKSPACE, assignment, references
from prem.codex import Codex
from prem.football import Invalid
from prem.league import Scenario
from prem.model import Model


class BriefTests(unittest.TestCase):
    def test_export_and_adapters_share_materials(self):
        for sc in (
            Scenario(club="CHE", roster="2026-27"),
            Scenario(preset="smoke"),
            Scenario(preset="single"),
        ):
            with self.subTest(sc=sc), TemporaryDirectory() as temp:
                task = build(Path(temp), sc, "Test")
                text = (task / "instruction.md").read_text()
                brief, marker, shell = text.partition(WORKSPACE)
                self.assertTrue(marker)
                self.assertIn("python play.py", shell)
                self.assertEqual(brief.strip(), assignment(sc))
                self.assertIn(sc.clubs[sc.club][0], brief)
                duration = "one match" if sc.weeks == 1 else f"{sc.weeks} matches"
                self.assertIn(f"over {duration}", brief)
                docs = "".join(
                    (task / "environment" / name).read_text() for name in REFERENCES
                )
                self.assertEqual(docs.strip(), references(sc.market))
                for factory in (Model, Codex):
                    local = factory()
                    local.set_scenario(sc)
                    host = factory()
                    host.set_task(brief, docs)
                    self.assertEqual(local.prompt, host.prompt)
                    self.assertTrue(host.prompt.startswith(assignment(sc)))
                    self.assertIn(references(sc.market), host.prompt)
                    self.assertNotIn("play.py", host.prompt)
                    self.assertNotRegex(
                        (text + host.prompt).lower(),
                        r"adaptive|baseline|seed|smoke|\{\{",
                    )

    def test_action_examples_are_json(self):
        text = (DOCS / "ACTIONS.md").read_text()
        plan, hold, change = [
            json.loads(raw) for raw in re.findall(r"```json\n(.*?)\n```", text, re.S)
        ]
        self.assertEqual(len(set(plan["xi"])), 11)
        self.assertEqual(hold, {"stop": "01-CHE-FUL@45", "hold": True})
        self.assertNotIn("hold", change)
        examples = [
            json.loads(line) for line in REPLY.splitlines() if line.startswith("{")
        ]
        self.assertEqual([item["action"] for item in examples], [plan, hold])
        with self.assertRaisesRegex(Invalid, 'top-level "action"'):
            Model().parse(json.dumps(plan))
