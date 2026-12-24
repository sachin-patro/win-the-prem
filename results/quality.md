# Benchmark quality audit

**Recommendation — keep model comparisons exploratory.** Stronger lineups
earned more points across all 40 matched seasons. Two issues can also move
a score for reasons managers may struggle to anticipate. The simulation
produces frequent dismissals, and the order of player numbers in a lineup
can change the result. Resolve those issues before publishing rankings.

This audit measures engine 1.0, configuration 1.1 and policy 2. It leaves
the match engine, prompts, scoring rules and previous runs unchanged.

## Which decisions matter?

The five scripts each played 38 matches with Arsenal, Fulham, Ipswich and
Chelsea on development seeds 1–10. That gives 40 club and seed combinations
and 200 seasons with the 2026/27 GW16 roster. The four clubs include the
development panel plus Chelsea. Each pair starts with the same schedule,
squads, budget and opponent policies. Decisions can change subsequent
fitness, availability and opponents' results.

| First policy minus second | Mean points per season | Paired 95% interval | Ahead / tied / behind |
|---|---:|---:|---:|
| Highest-rated XI − lowest-rated XI | +38.45 | +36.80 to +40.00 | 40 / 0 / 0 |
| Adaptive − adaptive without recruitment | +4.88 | +3.58 to +6.15 | 30 / 6 / 4 |
| Adaptive − adaptive holding at every stop | −1.00 | −2.05 to 0.00 | 16 / 2 / 22 |
| Adaptive − highest-rated XI | −1.23 | −2.90 to +0.33 | 12 / 2 / 26 |

The selection test changes only the rating order used to pick the XI and
bench. Both managers use the same formation preferences and tactics, skip
transfers and hold in play. Actual player ratings stay intact. This extreme
comparison tests whether selection matters at all. It gives no estimate of
the advantage from picking between two similarly rated players.

The recruitment test removes the market from the reference manager's
view. The hold test keeps the same opening policy and recruitment access
and declines every touchline change, including injury replacements.
Emergency actions outside manager stops still apply in all arms.

| Club | Adaptive | Hold | No transfers | Highest-rated | Lowest-rated |
|---|---:|---:|---:|---:|---:|
| Arsenal | 89.3 | 89.2 | 85.5 | 91.8 | 46.9 |
| Fulham | 36.0 | 39.9 | 23.7 | 36.6 | 2.2 |
| Ipswich | 27.1 | 30.6 | 27.3 | 27.2 | 14.0 |
| Chelsea | 72.7 | 69.4 | 69.1 | 74.4 | 13.1 |

Chelsea gained 3.3 points from the reference manager's in-game changes.
Fulham lost 3.9. Holding and the highest-rated XI both fall within the
uncertainty around the reference manager. The benchmark can use that
manager as a fixed comparison without assuming it plays optimally.

Intervals use 5,000 bootstrap draws of the ten seeds, keeping all four
clubs together per seed. Development results depend on this roster and
these scripts. No held-out seeds were used.

## Two issues to resolve

### 1. Dismissals dominate the disruptions

Count one league per seed, with Fulham controlled by the adaptive policy,
to avoid counting overlapping schedules from the other runs. Across
3,800 fixtures there were 10,061 goals, 2,148 injuries, 107 emergency
responses and **1,862 dismissals**. The ten leagues ranged from 173 to
198 dismissals each. The event log marked 1,554 as second bookings and
308 as straight reds.

For scale, the Premier League recorded 43–48 dismissals per season from
2018/19 through 2021/22, then 30 in 2022/23. The simulated average of
186.2 is about four times the earlier four-season mean of 45.5.
[Premier League disciplinary figures](https://www.premierleague.com/en/news/3533373)

Scoring averaged 2.65 goals per fixture. The Premier League recorded
1,084 goals in 380 fixtures in 2022/23, or 2.85 per game. Historical
seasons provide context rather than a target for this different roster.
[Premier League goal totals](https://www.premierleague.com/en/news/4016793)

In [the incident draw](../prem/match.py), an already-booked player
selected for another card always leaves the pitch. The event's
`second` flag records a previous booking even when the same draw clears
the straight-red threshold. Separate the two causes before tuning the
probability of a second booking. Recheck dismissals, goals and extra stops
together. A red card can consume one of only two extra stops per team.

### 2. XI order changes outcomes

Reverse the same starting XI in each opening fixture while keeping the
bench, tactics and seed fixed. The managed team holds at every stop.
**Seven of 40 scorelines changed, including two changes in points.**
Fulham on seed 6 went from a 1–2 loss to a 2–2 draw. Chelsea on seed 9
went from a 2–2 draw to a 3–2 win. Scores put the managed club first.

The engine uses the first and last defenders for wide channels. It
also indexes ordered lists when choosing finishers and card recipients.
The [action instructions](../prem/manager_docs/ACTIONS.md) specify role
counts but give no meaning to list order. Either document positional
slots explicitly or make equivalent lineups independent of input order.
Keep the old replay version available when changing that behavior.

## Can a live manager use the interface?

GPT-6.2 Sol submitted legal actions on its first attempt in seven selected
situations. Four were isolated observations from an earlier Chelsea run
with an empty manager note. They covered a lineup, two red-card stops and
an injury. At the injury stop the model replaced the injured midfielder
and used all five substitutions. A legal decision can still carry risk.
These selected examples cannot estimate a season completion rate.

For the other three situations, the model chose once per public snapshot.
Replay each choice and a hold over the same 100 continuation seeds, with
the same scripted policy for all later decisions. Each cell shows the
model choice followed by holding. The snapshots use simulated squads.

| Situation | Match points | Diagnostic after the decision | Diagnostic value |
|---|---:|---|---:|
| Protect a lead with ten players | 2.76 / 2.61 | Opponent box entries | 3.49 / 3.21 |
| Escape a high press | 2.36 / 2.24 | Own-third turnovers | 2.19 / 3.42 |
| Chase a goal after injury | 0.23 / 0.15 | Shots | 2.66 / 1.63 |

The lead-protection choice conceded more box entries and still earned
more points on average. Keep the diagnostic separate from the scoring
rule. Repeating the continuation samples simulation uncertainty around
a single choice. It does not sample new model decisions.

## Reproduce offline

From the repository root, run the following commands with Python 3.11 or later.

```sh
python3 -m prem.audit --workers 4 --output runs/quality.json
python3 -m unittest tests.test_audit
```

Use `--seeds 1` for a shorter check. The default sweep uses all ten
development seeds. Compare [the recorded rows](quality.json) with your
output. Each row overrides the example scenario's club and seed. Only
Fulham rows carry league event totals. The tests also replay the
[three saved decisions](quality-actions.json) against holding for
600 simulated finishes. Neither command contacts a provider.
