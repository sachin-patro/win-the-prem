#!/bin/sh
set -eu
cd /workspace
python - <<'PY'
from play import play

turn = play()
while not turn["done"]:
    obs = turn["observation"]
    if obs["phase"] == "window":
        action = dict(week=obs["week"], enter=False)
    elif obs["phase"] == "prematch":
        pool = sorted((p for p in obs["squad"] if not p["out"]),
                      key=lambda p: -p["rating"])
        for shape in ("4-4-2", "4-3-3", "4-5-1"):
            xi = []
            for role, count in zip("GDMF", [1, *map(int, shape.split("-"))]):
                xi.extend([p["id"] for p in pool if p["role"] == role][:count])
            if len(xi) == 11:
                break
        # Match the local strongest-XI policy's reserve coverage and ordering.
        reserves = [p for p in pool if p["id"] not in xi]
        bench = []
        for role in "GDMF":
            first = next((p["id"] for p in reserves if p["role"] == role), None)
            if first:
                bench.append(first)
        bench.extend(p["id"] for p in reserves if p["id"] not in bench)
        action = dict(week=obs["week"], formation=shape, xi=xi, bench=bench[:9], sign=None,
                      press="balanced", route="central", cover="balanced", outlet=False)
    else:
        action = dict(stop=obs["stop"], hold=True)
    turn = play(dict(turn=turn["turn"], action=action))
    if not turn["done"] and turn["correction"]:
        raise ValueError(turn["correction"])
PY
