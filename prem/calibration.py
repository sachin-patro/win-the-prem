"""Development-only paired sweeps. No inference and no held-out data."""

from dataclasses import replace
from pathlib import Path
from statistics import mean

from .league import DEVELOPMENT, Scenario
from .runner import run, save
from .study import report


def calibrate(root, club="FUL", seeds=DEVELOPMENT):
    rows = []
    for seed in seeds:
        for preset in ("standard", "thin", "congested"):
            sc = Scenario(club=club, seed=seed, preset=preset)
            for manager in ("adaptive", "strongest", "no_transfers"):
                if manager == "no_transfers":
                    if preset != "standard":
                        continue
                    sc = replace(sc, control="live")
                result = run(
                    sc, "strongest" if manager == "strongest" else "adaptive", root=root
                )
                rows.append(
                    dict(
                        seed=seed,
                        preset=preset,
                        manager=manager,
                        points=result["record"]["pts"],
                        fitness=result["run_in_fitness"],
                        available=result["available"],
                        spend=result["spend"],
                        run=result["run"],
                    )
                )
        print("Completed seed", seed, flush=True)
    save(Path(root) / "calibration.json", rows)
    for preset, manager in dict.fromkeys((r["preset"], r["manager"]) for r in rows):
        selected = [r for r in rows if (r["preset"], r["manager"]) == (preset, manager)]
        print(
            preset,
            manager,
            {
                k: round(mean(r[k] for r in selected), 2)
                for k in ("points", "fitness", "available", "spend")
            },
        )
    for preset in ("thin", "congested", "standard"):
        pairs = [
            tuple(
                next(
                    r["run"]
                    for r in rows
                    if r["seed"] == seed
                    and r["preset"] == preset
                    and r["manager"] == manager
                )
                for manager in ("strongest", "adaptive")
            )
            for seed in seeds
        ]
        result = report(root, pairs)
        for ext in ("md", "json"):
            path = Path(root) / f"report.{ext}"
            (Path(root) / f"{preset}.{ext}").write_bytes(path.read_bytes())
        print(preset, "strongest minus adaptive", result["mean"], result["ci95"])
    return rows
