"""Recompute the trial from the verifier's own settings, engine and raw attempts."""

from pathlib import Path

from harbor_prem.protocol import Manager
from prem.football import require
from prem.league import Scenario
from prem.runner import lines, read, run, save
from prem.study import report
from prem.viewer import render


def verify(settings, source, output):
    sc = Scenario(**settings["scenario"])
    attempts = iter(lines(source / "attempts.jsonl"))

    def exchange(view):
        packet = next(attempts, None)
        # Invalid is caught by the runner for legal football corrections.
        # Missing evidence must abort replay instead of triggering a fallback.
        if not isinstance(packet, dict) or packet.get("turn") != view["turn"]:
            raise ValueError("Missing or reordered attempt")
        return packet

    controller = Manager(settings["label"], exchange)
    result = run(sc, "model", controller, output)
    require(
        result["complete"] and next(attempts, None) is None,
        "Incomplete or extra actions",
    )
    candidate = result["run"]
    for name in ("manifest.json", "decisions.jsonl", "matches.jsonl", "result.json"):
        require(
            (output / candidate / name).read_bytes()
            == (source / candidate / name).read_bytes(),
            "Replay mismatch in " + name,
        )
    baseline = run(sc, root=output)
    pair = report(output, [(candidate, baseline["run"])])["pairs"][0]
    render(output)
    reward = {"completed": 1}
    if pair["delta"] is not None:
        reward["points_above_adaptive"] = pair["delta"]
    return reward


if __name__ == "__main__":
    output = Path("/logs/verifier")
    try:
        reward = verify(
            read(Path("/tests/settings.json")), Path("/episode"), output / "study"
        )
    except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
        print("Rejected episode", exc)
        reward = {"completed": 0}
    save(output / "reward.json", reward)
