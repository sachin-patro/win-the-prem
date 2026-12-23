# 2026/27 roster snapshot

The [CSV](2026-27-gw16.csv) is a reduced snapshot of the
[official FPL feed](https://fantasy.premierleague.com/api/bootstrap-static/)
retrieved on December 23, 2026, after Gameweek 16. It keeps football fields
for 580 players across the 20 current clubs. The feed changes throughout
the year. No live data is fetched during a benchmark. For the broader
registration list including academy players, see the
[Premier League squad lists](https://www.premierleague.com/en/news/4706139).

Players marked removed or unavailable (`u`, including transfers out and
loans away) were excluded. Injured, suspended and doubtful players remain
in the starting pool and begin healthy. Player IDs use the FPL player
code prefixed with P. Use the known name where supplied and first and
last name otherwise. Source roles are G, D, M and F. Selected wide attackers
count as forwards in the simulation so every squad supports three forwards.
The exact mapping is in [rosters.py](../rosters.py).

## Interpretation

Grades range from 20 to 99. They are simulator estimates, with no claim to
predict the real season. The club tiers are illustrative. Overall rating
uses the tier, minutes played and FPL price relative to position. FPL prices
in the file are in tenths of a million. The simulator does not treat them
as transfer fees. A 450-minute prior dampens small samples.

| Grade | Inputs | Match effect |
| --- | --- | --- |
| Pace | [Published sprint peaks](https://www.premierleague.com/en/news/4737123/) for 22 matched players, otherwise a rough proxy from role and expected attacking output | Wide attacks and counters |
| Strength | Role, recoveries and defensive actions as a physical contest proxy | Direct balls |
| Stamina | Minutes, starts and playing time per start | Fatigue |
| Passing | Role, overall and expected assists | Midfield control and buildup |
| Defending | Role, tackles, blocks, clearances and interceptions | Shot prevention and chance quality |
| Finishing | Role, goals and expected goals | Shot quality |
| Keeping | Overall and adjusted save rate | Opposition shot quality |

Only the optional `peak_kmh` field is a sprint measurement. The strength
grade is especially approximate. No strength testing data was available.
Simulated signings and youth call-ups receive positional estimates and a
`generated` flag. The benchmark starts a new 38-week season from this
snapshot. Its schedule, injuries and results are independent of real fixtures.

## Reproduction

The versioned input to the game is the CSV. The run manifest includes the
snapshot ID, grading version and file digest. To reproduce the reduction
from a previously saved GW16 bootstrap-static response, run

```sh
python3 -m prem.rosters bootstrap-static.json reduced.csv
cmp reduced.csv prem/data/2026-27-gw16.csv
```

The original response had SHA-256
`6827db3d006c5041916bee23f0ebb571a0c72a592aaec9462a613f6c4adca3c0`.
Later responses can differ. Give a refreshed dataset its own version
and retain this snapshot to preserve replay compatibility.
