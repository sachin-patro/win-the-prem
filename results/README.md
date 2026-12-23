# Development study · Fulham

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
kept an outlet. It conceded more entries. In continuation 8 both teams of
ten protecting the lead won, 1–0 with the switch and 2–0 holding, when a
central chance in minute 76 produced a second goal.

In Chase, Fulham trailed 0–1 at 76 minutes. The manager replaced injured
FUL10 with FUL11, pressed high and went wide with an outlet. On continuation
0 Fulham equalized from the left in minute 86 (0.139 xG). Holding left the
injured player's spot vacant. Brentford scored from the left on that same
minute (0.112 xG) to win 2–0. The replay examples select the first differing
score, so use the whole sweep to assess the effects.
