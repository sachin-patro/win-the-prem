# 2026/27 league data

## Fixture snapshot

[2026-27-fixtures.csv](2026-27-fixtures.csv) pins the 380 fixtures retrieved
on 26 December 2026 UTC. The [official FPL fixtures feed](https://fantasy.premierleague.com/api/fixtures/)
supplies the fixture ID, round (`event`), home club and away club.
The [FPL team list](https://fantasy.premierleague.com/api/bootstrap-static/)
maps club IDs to short names. The snapshot excludes dates, kickoff times,
scores, match status, difficulty ratings and statistics.

We checked every round and venue against the [Premier League fixture list](https://www.premierleague.com/en/news/4675097).
The article listed Liverpool hosting Brighton twice in the week 8 block,
once under each of two dates. FPL has a single fixture (ID 78) in week 8.
Counting that pairing once, the article and FPL agree on all 380 assignments.
Every group of ten consecutive FPL IDs, starting with 1–10, also matches
its numbered round from 1 to 38. There are no blank or double gameweeks.
The order within a round follows fixture ID. The simulator plays the managed
game first and completes the other nine before advancing the week. TV times
and subsequent schedule changes have no effect on play or recovery.

### Reproduce the fixture file

Run from the repository root with saved FPL responses named `fixtures.json`
and `bootstrap-static.json`. The first two SHA-256 values cover just the
selected source fields, sorted and encoded below. They allow unrelated live
fields to change. If rounds or pairings have moved since retrieval, use the
committed snapshot for this benchmark.

```sh
python3 - <<'PY'
import json
from hashlib import sha256
from pathlib import Path

def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

games = sorted([g["id"], g["event"], g["team_h"], g["team_a"]]
               for g in json.loads(Path("fixtures.json").read_bytes()))
teams = {str(t["id"]): t["short_name"]
         for t in json.loads(Path("bootstrap-static.json").read_bytes())["teams"]}
assert digest(games) == "8c9bb9b5818a81806704373a9d57842ff704d7ef59658f12d261587e924aeaf1"
assert digest(teams) == "d46569acf598b8a7a867ebf4a27919701431ffdfccf6bad3de1a16ac379333b0"
csv = "id,week,home,away\n" + "".join(
    f"{i},{w},{teams[str(h)]},{teams[str(a)]}\n" for i, w, h, a in games
)
assert sha256(csv.encode()).hexdigest() == "7cfb66cffeea7ab39dbc523fa7e6204a2dd6ca4092d862c68e80a31a20f17f64"
assert csv.encode() == Path("prem/data/2026-27-fixtures.csv").read_bytes()
PY
```

## Roster snapshot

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

## FC 27 ratings

[fc27.csv](fc27.csv) contains only the numeric fields used for this local
analysis and the reviewed FPL code to EA player ID mapping. Keep the FPL
club and role when the older ratings snapshot lists a different team.

* 542 players use MikeDPad's [EA SPORTS FC 27 Player Ratings, version 4](https://www.kaggle.com/datasets/mikedpad/ea-sports-fc27-player-ratings/versions/4).
  This is a September 12, 2026 snapshot of EA's public ratings for analysis
  and education. The source describes it as unofficial and non-commercial.
* Two more base items come from the October [FIFPlay dataset by samteoid, version 1](https://www.kaggle.com/datasets/samteoid/fc-27-players-dataset/versions/1).
  Leon Goretzka and Omar Richards use explicit item IDs to avoid upgraded
  cards. Kaggle lists Open Database and Database Contents licenses for
  this source. Ratings originate with EA Sports.
* Matching used date of birth with player name or club to find candidates,
  followed by name review and explicit matches for transfers, alternate
  spellings, twins and missing dates. The reviewed codes in the first two
  columns are authoritative. No personal dates, photos or card art are stored.
  The loader checks uniqueness and the required attributes for each role.

The 544 matches cover 313,680 of 314,185 minutes in this FPL snapshot
(99.84%). They include 27 of 29 Chelsea players and 29 of 32 Manchester
United players. The remaining 36 have no confident match in these sources.
Their overall and each individual attribute are the medians for rated players
in the same role with up to 90 minutes and an overall of 70 or lower. Public
state marks those profiles as `estimated`, matched players as `FC27`, and
fictional recruits or academy players as `generated`. The optional
[peak sprint speed](https://www.premierleague.com/en/news/4737123/) in km/h
is context only. Pace calculations use the FC rating.

[Paired tests](../../results/validation/attributes.md) demonstrate how these fields
affect play. Each run records the roster and ratings digests. To reproduce
the numerical columns, unzip the two sources above and run

```sh
python3 -m prem.fc27 players.csv fc27-players-2026-10-11.csv rebuilt.csv
cmp rebuilt.csv prem/data/fc27.csv
```

The importer checks both upstream file digests. It uses the existing ID
columns to select rows and never attempts a fuzzy match at runtime.

## Primary and alternate positions

[positions.csv](positions.csv) preserves primary position first, then
distinct alternatives for all 544 reviewed matches above. Of these, 357
have at least one alternate. Supplemental L/R foot markers are excluded.
The 36 unmatched players have an empty list. Fictional players use broad
roles too. Engine 1.2 records a separate position digest. The FC 27
`positioning` attribute remains a numerical skill.

Pass a fourth output path to the same importer to reproduce both files.

```sh
python3 -m prem.fc27 primary.csv supplement.csv ratings.csv positions.csv
cmp ratings.csv prem/data/fc27.csv
cmp positions.csv prem/data/positions.csv
```

## Player ages

[2026-27-ages.csv](2026-27-ages.csv) gives each roster player's age in whole
years on 22 August 2026, the start of the season. Seven players have no known
age. The file has no dates of birth. It comes from the same FPL response as
the roster below.

```sh
python3 -m prem.market bootstrap-static.json ages.csv
cmp ages.csv prem/data/2026-27-ages.csv
```

## Transfer prices and budgets

Prices and budgets are simulation assumptions shaped by public figures. The
numbers are in [config.py](../config.py) and the rules in
[market.py](../market.py).

**Prices.** A player's value is £45m at a rating of 80. Each extra rating
point adds 18.5%, and each year past 25 takes off 21%. A club asks 1.4 times
that value for a player in its best eleven. The formula was fitted to 35
transfers between Premier League clubs in summer 2026, with fees collected by
[Squawka](https://www.squawka.com/en/features/premier-league-transfers-confirmed-2026-summer-window/)
and [Sports Illustrated](https://www.si.com/soccer/premier-league-done-deals-every-2026-27-summer-transfer).
The players, ages and fees are in [test_market.py](../../tests/test_market.py),
which checks that at least 30 fall within half to double the formula's price.
Contract length, wages and injuries are not modeled.

**Budgets.** The managed club starts with £100m. Every other club's budget
follows its 2024/25 income as reported by SportsPro and The Accounts, scaled
so that Chelsea's income equals £100m and rounded to £5m. Ipswich and the four
clubs outside the Premier League that season get the lowest, £30m. These are not real transfer budgets,
which clubs don't publish.

## Reproducing the FPL roster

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
