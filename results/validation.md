# Development benchmark · Engine 1.2

**All 40 opening fixtures produced identical event logs after reversing
the submitted XI.** The disciplinary changes also held up after introducing
named positions. The ten simulated leagues averaged 46.8 dismissals per
380 fixtures, with a range of 39–53.

## What changed across revisions

| Development measure | [Original](quality.md) | [Card changes](discipline.md) | [Named positions](validation.json) |
|---|---:|---:|---:|
| Engine | 1.0 | 1.1 | 1.2 |
| Dismissals per league | 186.2 | 47.1 | 46.8 |
| Goals per league | 1,006.1 | 1,005.4 | 1,003.7 |
| Opening scores affected by XI order | 7/40 | 7/40 | 0/40 |
| Opening points affected by XI order | 2/40 | 1/40 | 0/40 |

Each revision used five scripted managers, four clubs and ten development
seeds for 200 full seasons. For league totals, count only the reference
manager's Fulham runs to avoid double counting. The final 3,800 fixtures
included 272 straight reds, 196 second-yellow dismissals, 2,150 injuries
and 45 emergency responses. The card rates and position costs are
simulation assumptions calibrated on development data.

The separate ordering check plays each club's first fixture twice with
the same highest-rated XI, bench and opening tactics. The managed club
holds throughout. The order of the submitted XI is reversed in the
second run. The check compares every recorded event through minute 90,
including scorers and card recipients. Changing an explicit assignment
can still change the result.

## Manager decisions

| First policy minus second | Mean points per season | Paired 95% interval |
|---|---:|---:|
| Highest-rated XI − lowest-rated XI | +35.775 | +34.12 to +37.70 |
| Reference − reference without recruitment | +5.825 | +4.80 to +6.75 |
| Reference − hold at every stop | −0.925 | −2.10 to 0.00 |
| Reference − highest-rated XI | +0.150 | −0.95 to +1.40 |

The selection comparison tests extreme choices. The recruitment effect
depends on the scripted market and should be rechecked if it changes.
The touchline result gives no clear reason to reward activity itself.
The simulation awards match points and permits holding at every stop.

The reference manager averaged 90.3 points with Arsenal, 35.6 with Fulham,
24.2 with Ipswich and 73.6 with Chelsea. Intervals resample the ten seeds
5,000 times with all clubs together. These figures are development
diagnostics. They cannot establish how well a live model will manage a
season. No held-out seed or paid call was used in this revision.

## Reproduce the comparison

The [frozen output](validation.json) records engine 1.2, config 1.3,
schema 2, the roster and position digests, the common model prompt
template digest, squad number format, note length, default response
limit and ten-attempt rule. Each row replaces the example scenario's
club and seed. A live comparison must additionally pin provider,
model version, budget and any adapter-specific settings.

```sh
python3 -m prem.audit --workers 4 --output runs/validation.json
cmp runs/validation.json results/validation.json
python3 -m unittest discover
```

CI replays the first development seed and compares all four rows with
the saved results. It also recomputes every summary, checks the common
prompt and scenario settings and verifies the historical replays.
Use a fresh output directory for future studies. Preserve earlier
records when changing the engine or benchmark protocol.
