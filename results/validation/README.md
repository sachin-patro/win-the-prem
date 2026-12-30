# Match engine checks

These checks use scripted managers, development seeds 1–10 and a
generated schedule. The [Chelsea leaderboard](../README.md) uses the
published 2026/27 fixtures and separate match seeds.

## Does the order of player IDs affect a match?

With engine 1.2, reversing the starting XI list produced identical events
in all 40 opening fixtures. Each pair used the same players, bench, tactics
and seed. The managed team held its plan throughout. Assigning a player to
a different position can still change the result.

## How often are players sent off?

The simulator averaged 46.8 dismissals per season over 3,800 fixtures.
There were 272 straight reds and 196 dismissals for a second yellow.
We count one league per seed to avoid counting overlapping simulations
more than once.

| Engine | Dismissals per season | Opening scores changed by XI order |
| --- | ---: | ---: |
| [1.0](../../tests/fixtures/audit/quality.json) | 186.2 | 7 of 40 |
| [1.1](../../tests/fixtures/audit/discipline.json) | 47.1 | 7 of 40 |
| [1.2](../../tests/fixtures/audit/validation.json) | 46.8 | 0 of 40 |

## Reproduce the checks

The [audit](../../prem/audit.py) runs five scripted policies across Arsenal,
Fulham, Ipswich and Chelsea for ten seeds each. The comparison uses the
original scripted manager and market. It takes 200 seasons to reproduce
the full file. For a shorter check, run the unit tests alone.

```sh
python3 -m prem.audit --workers 4 --output runs/validation.json
cmp runs/validation.json tests/fixtures/audit/validation.json
python3 -m unittest tests.test_audit
```

[How individual player attributes affect match events](attributes.md)
