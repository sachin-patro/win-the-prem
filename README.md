# Win the Prem

Local Python simulator for the [club management benchmark](benchmark-spec.md).
Real 2024/25 club names, simulated squads, scouting, fixtures and results.
Use Python 3.11+ from this checkout. No runtime dependencies.

```sh
python3 -m prem match --seed 9
python3 -m prem match --snapshot protect
python3 -m prem match --snapshot press --auto
python3 -m prem match --snapshot chase
python3 -m unittest discover -v
```

In the friendly you manage Fulham from the first stoppage. Press Enter for the
script's suggestion, enter `h` to hold, or paste a JSON action, for example
`{"stop":"friendly-FUL-BRE@75","cover":"left","press":"low"}` in **protect**.
Use `"subs":[["offID","onID"]]` including the injured ID at a forced stop.
At most five changes in three windows plus half time. If extra stops run out,
the freshest same-role reserve replaces a forced injury if legal. Otherwise
the team plays short. Holding at an injury leaves that position vacant.

The frozen scenarios are actual match states. Regenerate with
`python3 -m prem.scenarios` after changing simulation parameters.

## Play or simulate a season

```sh
python3 -m prem season --manager human --club FUL --seed 3
python3 -m prem season --manager human --club FUL --seed 3 --resume
python3 -m prem season --manager adaptive --club ARS --seed 2
python3 -m prem replay runs/ARS-standard-2-adaptive-*
```

Use a new `--root` directory for an independent repeat. Ctrl-C pauses a
season. Resume with the original flags plus `--resume`. The decision journal
is authoritative. Resume reconstructs the current fixture from committed
actions and rebuilds the match log. Replay checks observations, matches,
signings and the table without invoking a manager.

The Python interface is `prem.league.League(Scenario(...))`. Call `observe()`,
then `submit_matchweek(plan)` or `submit_touchline_action(action)`. Each
submission returns the next observation. Rejected actions raise
`prem.football.Invalid` without moving time. The runner allows one correction
then records a scripted fallback. Enter accepts the suggested JSON in human
mode. At kickoff submit week, optional sign ID, xi, bench, formation
(4-3-3, 4-4-2, 4-5-1), press (low/balanced/high), route (central/wide/direct),
cover (left/center/right/balanced) and outlet (boolean). At a stop send its
stop ID and any changes or hold. Match scores are us first. Events use 0 for
home and 1 for away. Entry counts use the defending side's perspective.

| Preset | Weeks | Difference from standard |
| --- | --- | --- |
| standard | 38 | Fulham, 24 players, £45m, normal scouting and availability, 34 fitness recovered per week |
| thin | 38 | Managed club starts with 16 players |
| congested | 38 | All teams recover 21 before weeks 31–36 |
| smoke | 2 | Tool checks only |

Use `--preset`, `--club`, `--depth` (15–30), `--budget` (£m), `--noisy`
or `--injury` (a regular misses weeks 20–23). The default `--control full`
includes recruitment in weeks 1 and 20. `live` excludes transfers,
`prematch` also delegates stops to the adaptive script, and `scripted`
delegates everything. All clubs use the same match rules. A low-rated youth
player is called up only when injuries leave no legal formation.
