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
