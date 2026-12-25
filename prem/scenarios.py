"""Frozen, playable states taken from simulated fixtures."""

import json
from copy import deepcopy
from pathlib import Path

from . import VERSION, positions
from .config import COACHES
from .football import hold, opening, squad, touchline
from .match import advance, fixture, observe, score, side, stats

SNAPSHOTS = Path(__file__).with_name("snapshots")
SIGNALS = {"protect": "entries_against", "press": "own_third_losses", "chase": "shots"}


def friendly(seed, plan=None, *, engine=VERSION):
    sides = []
    for club, coach in [("FUL", "possession"), ("BRE", "pressing")]:
        pool = squad(seed, club)
        default = opening(dict(squad=list(pool.values()), week=1), coach=COACHES[coach])
        sides.append(
            side(club, pool, plan if not sides and plan else default, engine=engine)
        )
    return fixture(seed, "friendly-FUL-BRE", *sides, engine=engine)


def freeze():
    missing = set(SIGNALS)
    for seed in range(10000):
        # Preserve the original pre-decision histories across engine revisions.
        m = advance(friendly(seed, engine="1.0"))
        while m["minute"] < 90:
            o = observe(m)
            name = None
            if (
                o["minute"] == 75
                and o["score"] == [1, 0]
                and o["counts"] == [10, 11]
                and any(e["kind"] == "red" and e["team"] == 0 for e in m["events"])
            ):
                name = "protect"
            if (
                o["minute"] == 45
                and o["recent"]["us"]["own_third_losses"] >= 6
                and o["opponent"]["press"] == "high"
            ):
                name = "press"
            if (
                o["minute"] >= 60
                and o["minute"] <= 78
                and o["forced"]
                and o["score"][0] + 1 == o["score"][1]
            ):
                name = "chase"
            if name in missing:
                (SNAPSHOTS / f"{name}.json").write_text(
                    json.dumps(
                        {k: v for k, v in m.items() if k != "engine"},
                        sort_keys=True,
                        indent=1,
                    )
                    + "\n"
                )
                missing.remove(name)
                if not missing:
                    return
            advance(m, hold(o))
    raise RuntimeError(missing)


def load(name, *, engine=VERSION):
    if name not in SIGNALS:
        raise ValueError(name)
    state = json.loads((SNAPSHOTS / f"{name}.json").read_text())
    if engine == "1.2":
        for team in state["sides"]:
            positions.deploy(team, {})
    return dict(state, engine=engine)


def branch(snapshot, action, seed):
    m = deepcopy(snapshot)
    start = len(m["events"])
    m["seed"] = f"continuation-{seed}"
    decisions = []
    while m["minute"] < 90:
        obs = observe(m)
        choice = action if not decisions else touchline(obs)
        decisions.append(dict(observation=obs, action=choice))
        advance(m, choice)
    us, them = score(m)
    ours = stats(m["events"][start:], 0)
    theirs = stats(m["events"][start:], 1)
    return dict(
        points=3 if us > them else int(us == them),
        score=[us, them],
        entries_against=sum(theirs["entries"].values()),
        own_third_losses=ours["own_third_losses"],
        shots=ours["shots"],
        events=m["events"],
        decisions=decisions,
    )


if __name__ == "__main__":
    freeze()
