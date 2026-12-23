import base64
import gzip
import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.league import Scenario
from prem.runner import lines, read
from prem.study import evaluate, touch_study
from prem.viewer import data, render


class ViewerTests(unittest.TestCase):
    def test_viewer_uses_exported_pair(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            report = evaluate(root, [Scenario()], "strongest")
            page = render(root).read_text()
            for marker in ("__SCRIPT__", "__STYLE__", "__STADIUM__", "__BUNDLE__"):
                self.assertNotIn(marker, page)
            encoded = re.search(r'atob\(\s*["\x27]([a-zA-Z0-9+/=]+)', page)[1]
            payload = json.loads(gzip.decompress(base64.b64decode(encoded)))
            self.assertEqual(payload["pair"], report["pairs"][0])
            for run, key in zip(
                payload["runs"], ["candidate", "baseline"], strict=True
            ):
                folder = root / payload["pair"][key]
                self.assertEqual(
                    run["weeks"][-1]["table"], read(folder / "result.json")["table"]
                )
                self.assertEqual(
                    [d for week in run["weeks"] for d in week["decisions"]],
                    list(lines(folder / "decisions.jsonl")),
                )
                for week in run["weeks"]:
                    game = week["games"][0]
                    self.assertIn("FUL", (game["home"], game["away"]))
                    side = game["starting"][int(game["away"] == "FUL")]
                    squad = week["decisions"][0]["observation"]["squad"]
                    for player in squad:
                        self.assertEqual(side["names"][player["id"]], player["name"])
                    self.assertEqual(
                        game["score"],
                        [
                            sum(
                                e.get("outcome") == "goal" and e["team"] == t
                                for e in game["events"]
                            )
                            for t in (0, 1)
                        ],
                    )

    def test_snapshot_view(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            touch_study(root, count=2)
            cases = data(root)["cases"]
            self.assertEqual(len(cases), 3)
            for case in cases:
                self.assertEqual(
                    case["runs"][0]["weeks"][0]["decisions"][0]["action"],
                    case["summary"]["action"],
                )
