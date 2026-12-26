# Development results

These results use the original adaptive script. The current reference manager
([reference.py](../prem/reference.py)) is stronger, so do not compare its
scores with the figures below.

## Standard three-club panel

The adaptive script earned **2.27 more points per season** on average
than strongest-XI selection. Under the benchmark convention, strongest XI
scored **−2.27 points above adaptive** (paired 95% interval −3.53 to −1.03).
All 30 pairs finished. The 60 seasons included 11,024 decisions, no invalid
submissions, no fallbacks and no model calls. The [per-season CSV](panel.csv)
uses candidate for strongest XI and baseline for adaptive.

| Club | Pairs | Strongest XI pts | Adaptive pts | Difference | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Arsenal | 10 | 87.1 | 88.9 | −1.8 | −5.2 to +1.2 |
| Fulham | 10 | 51.7 | 55.2 | −3.5 | −5.9 to −1.3 |
| Ipswich Town | 10 | 24.3 | 25.8 | −1.5 | −4.0 to +1.2 |

The panel uses development seeds 1–10 across all three clubs. Fulham's
standard pairs also appear in the calibration study. The aggregate interval
resamples seeds with all three clubs together. Held-out seeds were unused.
[Download the full example report, replays and logs](example.zip).

## Fulham calibration

Engine 1.0, configuration 1.1, control policy 2. All football data is simulated.
[70 individual seasons](calibration.json) cover seeds 1–10. Each comparison
keeps club, calendar and seed fixed. All runs completed with no invalid actions,
fallbacks or model calls. These seeds were used for tuning.

| Preset | Adaptive pts | Strongest XI pts | Strongest minus adaptive | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Standard | 55.2 | 51.7 | −3.5 | −5.9 to −1.3 |
| Thin bench | 51.2 | 52.3 | +1.1 | −4.1 to +5.4 |
| Congested run-in | 55.4 | 46.3 | −9.1 | −11.8 to −6.2 |

The strongest-XI script picks by rating, prefers 4-4-2, holds and never buys.
Several choices differ between controllers. For an isolated recruitment
comparison, running the adaptive manager with the market disabled lowered
its standard mean from 55.2 to 52.3 points. It spent £38m on average when
allowed to recruit.

The thin preset cut the adaptive manager's available players from 24.68 to
16.82 on average. An initial sweep exposed low fitness with that squad.
Restricting high pressing below 93 average fitness instead of 86 raised
thin-bench run-in fitness from 89.17 to 92.31. The interval still covers
either manager winning that comparison.

Short rest lowered mean available-player fitness before weeks 31–36 from
95.45 to 90.33 for adaptive and from 98.78 to 81.87 for strongest XI.
The adaptive manager's points held steady despite the lower fitness.
Intervals resample paired seeds 5,000 times. Ten development seeds for one
club cannot establish generalization to new clubs or managers.

## One decision, 100 continuations per snapshot

[Individual pairs and actions](touchline.json) use the same continuation
draws and later scripted policy. Numbers list response first, hold second.

| Situation | Signal | Mean signal | Mean match points |
| --- | --- | --- | --- |
| Protect | Opponent box entries | 3.66 / 3.21 | 2.64 / 2.61 |
| Press | Own-third turnovers | 2.21 / 3.42 | 2.27 / 2.24 |
| Chase | Shots | 2.56 / 1.63 | 0.20 / 0.15 |

At 75 minutes in Protect the adaptive response sat deep, played direct and
kept an outlet. It conceded more entries. In continuation 8 Fulham won 1–0 with the switch.
Holding produced a second goal from a central chance in minute 76 for a
2–0 win.

In Chase, Fulham trailed 0–1 at 76 minutes. The manager replaced injured
FUL10 with FUL11, pressed high and went wide with an outlet. On continuation
0 Fulham equalized from the left in minute 86 (0.139 xG). Holding left the
injured player's spot vacant. Brentford scored from the left on that same
minute (0.112 xG) to win 2–0. The replay examples select the first differing
score, so use the whole sweep to assess the effects.
