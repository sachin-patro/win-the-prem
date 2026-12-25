"""Recompute the trial from the verifier's own settings, engine and raw attempts."""

from json import JSONDecodeError
from pathlib import Path

from harbor_prem.protocol import Manager
from prem.league import Scenario
from prem.notebook import DOCUMENT, JOURNAL
from prem.runner import lines, read, run, save
from prem.study import report
from prem.viewer import render


class BadJournal(ValueError):
    """Abort replay without triggering the runner's Invalid action correction."""


def verify(settings, source, output):
    sc = Scenario(**settings["scenario"])
    attempts = iter(lines(source / "attempts.jsonl"))
    end = object()

    def packet():
        try:
            return next(attempts, end)
        except (JSONDecodeError, UnicodeDecodeError) as exc:
            raise BadJournal("Malformed attempt journal") from exc

    def exchange(view):
        item = packet()
        if (
            not isinstance(item, dict)
            or type(item.get("turn")) is not int
            or item["turn"] != view["turn"]
        ):
            raise BadJournal("Missing or reordered attempt")
        return item

    controller = Manager(settings["label"], exchange)
    result = run(sc, "model", controller, output)
    exhausted = result["failure_type"] in ("attempts_exhausted", "notebook_limit")
    if (not result["complete"] and not exhausted) or packet() is not end:
        raise BadJournal("Incomplete or extra actions")
    candidate = result["run"]
    files = ["manifest.json", "decisions.jsonl", "matches.jsonl", "result.json"]
    files.extend([DOCUMENT, JOURNAL])
    if result["pending_errors"]:
        files.append("pending.json")
    for name in files:
        expected = (output / candidate / name).read_bytes()
        if (source / candidate / name).read_bytes() != expected:
            raise BadJournal("Replay mismatch in " + name)
    baseline = run(sc, root=output)
    pair = report(output, [(candidate, baseline["run"])])["pairs"][0]
    if exhausted or pair["exclusion"]:
        print("Incomplete episode", pair["exclusion"])
        return {"completed": 0}
    render(output)
    reward = {"completed": 1}
    if pair["delta"] is not None:
        reward["points_above_adaptive"] = pair["delta"]
    return reward


def grade(settings, source, output):
    # Missing files and internal failures must reach Harbor as infrastructure
    # errors, without producing a misleading zero for the manager.
    try:
        reward = verify(settings, source, output / "study")
    except BadJournal as exc:
        print("Rejected episode", exc)
        reward = {"completed": 0}
    save(output / "reward.json", reward)


if __name__ == "__main__":
    grade(read(Path("/tests/settings.json")), Path("/episode"), Path("/logs/verifier"))
