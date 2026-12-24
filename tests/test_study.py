import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.football import Invalid
from prem.league import Scenario
from prem.model import Model, fake_client
from prem.runner import read, replay, run
from prem.study import interval, paired, touch_study


class StudyTests(unittest.TestCase):
    def test_offline_full_season(self):
        def client(body):
            payload = json.loads(body["messages"][-1]["content"])
            self.assertNotIn("seed", str(payload))
            self.assertLessEqual(len(payload["note"]), 400)
            return fake_client(body)

        with TemporaryDirectory() as root:
            fake = run(Scenario(), "fake", Model(client=client), root)
            self.assertTrue(fake["complete"])
            self.assertEqual(fake["calls"], fake["decisions"])
            self.assertEqual(
                (fake["tokens"], fake["invalid"], fake["first_attempt_validity"]),
                (0, 0, 1),
            )
            self.assertTrue(replay(Path(root) / fake["run"]).done)

    def test_transport_and_invalid(self):
        def failing(body):
            raise TimeoutError()

        sc = Scenario(preset="smoke")
        with TemporaryDirectory() as root:
            b = run(sc, root=root)
            f = run(sc, "fake", Model(client=failing), root)
            self.assertFalse(f["complete"])
            self.assertIn("ProviderFailure", f["failure"])
            self.assertEqual(f["invalid"], 0)
            self.assertEqual(paired(root, [(f["run"], b["run"])])["n"], 0)

            def correct(body):
                data = fake_client(body)
                data["usage"]["total_tokens"] = 40
                if not json.loads(body["messages"][1]["content"])["correction"]:
                    data["choices"][0]["message"]["content"] = "bad"
                return data

            r = run(sc, "fake", Model(client=correct), root, resume=True)
            self.assertEqual(r["invalid"], r["decisions"])
            self.assertEqual(r["calls"], 1 + 2 * r["decisions"])
            self.assertEqual(r["tokens"], 80 * r["decisions"])
            self.assertEqual(r["first_attempt_validity"], 0)
            self.assertEqual(paired(root, [(r["run"], b["run"])])["n"], 0)
            wrong = run(Scenario(preset="smoke", seed=2), root=root)
            with self.assertRaises(Invalid):
                paired(root, [(r["run"], wrong["run"])])
            self.assertEqual(interval({1: [3, 1], 2: [2]}), [2, 2])

    def test_touchline(self):
        with TemporaryDirectory() as root:
            study = touch_study(root, "fake", count=4)
            for name, r in study.items():
                self.assertEqual(r["usage"]["calls"], 1)
                example = read(Path(root) / (name + ".json"))
                obs = example["candidate"]["decisions"][0]["observation"]
                self.assertEqual(
                    example["baseline"]["decisions"][0]["observation"], obs
                )
                self.assertEqual(len(r["rows"]), 4)
