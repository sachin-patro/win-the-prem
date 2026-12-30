import base64
import gzip
import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from prem.crests import load
from prem.league import Scenario
from prem.model import Model, fake_client
from prem.runner import lines, read, run
from prem.study import evaluate, touch_study
from prem.viewer import data, render


class ViewerTests(unittest.TestCase):
    def test_downloadable_replays_include_license_notices(self):
        repo = Path(__file__).resolve().parents[1]
        with ZipFile(repo / "results/examples/example.zip") as archive:
            for path in ("paired/replay.html", "touchline/replay.html"):
                page = archive.read(path)
                for notice in ("LICENSE", "prem/web/archivo-LICENSE.txt"):
                    with self.subTest(page=path, notice=notice):
                        self.assertIn((repo / notice).read_bytes(), page)

    def test_viewer_uses_exported_pair(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            report = evaluate(root, [Scenario()], "strongest")
            page = render(root).read_text()
            repo = Path(__file__).resolve().parents[1]
            for name in ("LICENSE", "prem/web/archivo-LICENSE.txt"):
                self.assertIn((repo / name).read_text(), page)
            for marker in ("__SCRIPT__", "__STYLE__", "__BUNDLE__", "__FONT"):
                self.assertNotIn(marker, page)
            encoded = re.search(r'atob\(\s*["\x27]([a-zA-Z0-9+/=]+)', page)[1]
            payload = json.loads(gzip.decompress(base64.b64decode(encoded)))
            self.assertEqual(payload["pair"], report["pairs"][0])
            self.assertEqual(payload["crests"], {})

            def final(key):
                table = read(root / payload["pair"][key] / "result.json")["table"]
                return next(row for row in table if row["club"] == "FUL")

            season = payload["run"]
            self.assertEqual(season["weeks"][-1]["row"], final("candidate"))
            for week in season["weeks"]:
                self.assertIn(week["row"], week["table"])
                self.assertEqual(len(week["table"]), 20)
            self.assertEqual(payload["baseline"][-1], final("baseline"))
            self.assertEqual(len(payload["baseline"]), len(season["weeks"]))
            shown = [d for week in season["weeks"] for d in week["decisions"]]
            slots = [d.pop("slots", None) for d in shown]
            folder = root / payload["pair"]["candidate"]
            self.assertEqual(shown, list(lines(folder / "decisions.jsonl")))
            for d, spots in zip(shown, slots, strict=True):
                if spots:
                    self.assertLessEqual(set(spots.values()), {*d["action"]["xi"]})
            for week in season["weeks"]:
                game = week["game"]
                self.assertIn("FUL", (game["home"], game["away"]))
                side = game["starting"][int(game["away"] == "FUL")]
                for player in week["decisions"][0]["observation"]["squad"]:
                    self.assertEqual(side["names"][player["id"]], player["name"])
                goals = [
                    e["team"] for e in game["events"] if e.get("outcome") == "goal"
                ]
                self.assertEqual(game["score"], [goals.count(0), goals.count(1)])

    def test_each_decision_shows_the_notebook_at_that_moment(self):
        """An entry in the first window appears from that decision on, beside the agent's thinking."""

        def client(body):
            reply = fake_client(body)
            message = reply["choices"][0]["message"]
            message["reasoning"] = "Their left side looks weak."
            state = json.loads(body["messages"][-1]["content"])
            deciding = state["observation"].get("window", {}).get("stage") == "enter"
            if deciding and not state.get("notebook_results"):
                entry = dict(op="append", text="Attack their left.")
                message["content"] = json.dumps(dict(notebook=entry))
            return reply

        with TemporaryDirectory() as temp:
            result = run(
                Scenario(club="CHE", roster="2026-27", preset="single"),
                "fake",
                Model(client=client),
                temp,
            )
            season = data(Path(temp) / result["run"])["run"]
        versions = season["notebooks"]
        self.assertEqual(versions[0], "")
        self.assertIn("Attack their left.", versions[1])
        first, *later = season["weeks"][0]["decisions"]
        self.assertEqual(
            (first["notebook"]["before"], first["notebook"]["after"]), (0, 1)
        )
        self.assertEqual(first["notebook"]["events"][0]["request"]["op"], "append")
        for d in later:
            self.assertEqual((d["notebook"]["before"], d["notebook"]["after"]), (1, 1))
        for d in (first, *later):
            for reply in d["notebook"]["replies"]:
                self.assertEqual(reply["reasoning"], "Their left side looks weak.")
        # The page uses the squad numbers that the agent saw.
        kickoff = next(d for d in later if d["observation"]["phase"] == "prematch")
        squad = {p["id"] for p in kickoff["observation"]["squad"]}
        self.assertLessEqual(set(kickoff["action"]["xi"]), squad)
        self.assertEqual(set(kickoff["slots"].values()), set(kickoff["action"]["xi"]))
        game = season["weeks"][0]["game"]
        starting = game["starting"][int(game["away"] == "CHE")]
        self.assertEqual(
            {season["playerIds"][n] for n in kickoff["action"]["xi"]},
            set(starting["xi"]),
        )

    def test_transfers_list_every_deal_of_the_managed_club(self):
        with TemporaryDirectory() as temp:
            result = run(Scenario(club="CHE", roster="2026-27"), root=temp)
            windows = data(Path(temp) / result["run"])["run"]["transfers"]
        self.assertEqual([w["week"] for w in windows], [1, 20])
        made = [s for s in result["signings"] if "CHE" in (s["club"], s["seller"])]
        shown = [d for w in windows for d in w["deals"]]
        self.assertEqual(
            [(d["name"], d["fee"], d["kind"] == "buy") for d in shown],
            [(s["name"], s["fee"], s["club"] == "CHE") for s in made],
        )
        for w in windows:
            change = sum(d["fee"] * (1, -1)[d["kind"] == "buy"] for d in w["deals"])
            self.assertEqual(w["after"] - w["before"], change)
            names = {d["name"] for d in w["deals"]}
            self.assertTrue(names.isdisjoint(t["name"] for t in w["missed"]))
            self.assertTrue(w["missed"])
            for d in w["deals"]:
                self.assertEqual(d["matches"], 39 - w["week"])
                self.assertLessEqual(d["starts"], d["matches"])
                self.assertLessEqual(d["fee"], d["price"] * 1.1 + 1)
        self.assertTrue(any(d["starts"] for d in shown))

    def test_crests_are_optional_and_cached(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "crests"
            with patch("prem.crests.urlopen", side_effect=OSError):
                self.assertEqual(load(["CHE", "ARS"], folder), {})
            with patch("prem.crests.urlopen") as fetch:
                fetch.return_value.__enter__.return_value.read.return_value = svg
                self.assertEqual(load(["CHE"], folder), {"CHE": svg.decode()})
                self.assertEqual(load(["CHE"], folder), {"CHE": svg.decode()})
                fetch.assert_called_once()

    def test_snapshot_view(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            touch_study(root, count=2)
            cases = data(root)["cases"]
            self.assertEqual(len(cases), 3)
            for case in cases:
                self.assertEqual(
                    case["weeks"][0]["decisions"][0]["action"],
                    case["summary"]["action"],
                )
