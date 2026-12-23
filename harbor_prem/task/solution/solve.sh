#!/bin/sh
set -eu
cd /workspace
python - <<'PY'
from play import play

turn = play()
while not turn["done"]:
    obs = turn["observation"]
    if obs["phase"] == "prematch":
        pool = sorted((p for p in obs["squad"] if not p["out"]),
                      key=lambda p: -p["rating"])
        for shape in ("4-4-2", "4-3-3", "4-5-1"):
            xi = []
            for role, count in zip("GDMF", [1, *map(int, shape.split("-"))]):
                xi.extend([p["id"] for p in pool if p["role"] == role][:count])
            if len(xi) == 11:
                break
        bench = [p["id"] for p in pool if p["id"] not in xi][:9]
        action = dict(week=obs["week"], formation=shape, xi=xi, bench=bench,
                      press="balanced", route="central", cover="balanced", outlet=False)
    else:
        action = dict(stop=obs["stop"], hold=True)
    turn = play(dict(turn=turn["turn"], action=action))
    if not turn["done"] and turn["correction"]:
        raise ValueError(turn["correction"])
PY
