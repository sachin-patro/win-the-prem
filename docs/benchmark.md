# How the benchmark works

See the [benchmark specification](../benchmark-spec.md) for the match engine and competition rules.

## One club, three seasons

Run a complete offline development comparison with Chelsea. The strongest-XI
script plays three fresh seasons, each paired with a separate adaptive season.

```sh
python3 -m prem evaluate --roster 2026-27 --club CHE --trials dev --manager strongest --root runs/chelsea-trials
python3 -m prem view runs/chelsea-trials --pair 2
```

Use `--manager fake` with a fresh root to test the model interface offline.
For a [multi-model comparison](models.md#compare-models-with-openrouter), replace
`--seed 1 --preset smoke` in that example with `--trials dev`. Each model
gets the same three match seeds (1, 2, 3) and manages only the chosen club.
Reserve `--trials held` (1001, 1002, 1003) for a frozen comparison in a
separate directory. Both options require the 2026/27 roster and a 38-match
preset. Pick one of `--trials`, `--panel` or `--seed`.

All 2026/27 runs use the same 38 published rounds for all 20 clubs.
The table starts empty even though the squad snapshot is from GW16.
Each season resets squads, ratings, budgets, coaches, reports, squad numbers,
notes and the notebook. Both transfer windows, generated player profiles,
scouting noise and the optional training injury draw use a fixed setup seed
of 1. Only in-match draws depend on the trial seed. Decisions and events
can change later fitness, availability, spending and results. For instance,
the training injury selects from the regular starters still available.

The operator manifest records calendar 2, the fixture SHA-256 and seed
policy 2. Calendar 1 reproduces generated schedules for simulated squads,
older replays and the frozen `prem.audit` study. Keep those results separate
from fixed-fixture comparisons.

## Other evaluations

[Frozen engine 1.2 validation](../results/validation.md) · [Disciplinary calibration](../results/discipline.md) · [Benchmark quality audit](../results/quality.md) · [Development results, uncertainty and example decisions](../results/README.md)

```sh
python3 -m prem evaluate --manager strongest --root runs/paired
python3 -m prem evaluate --manager fake --root runs/offline
python3 -m prem touchline --count 100
python3 -m prem calibrate --root runs/dev
python3 -m prem evaluate --panel dev --root runs/panel
```

## Reading the report

Before the first call, `evaluate` lists every planned pair in `report.md` and
`report.json`. Each started run has a separate folder with its manifest,
decisions.jsonl, matches.jsonl and result.json. Its trace.jsonl records when the
run happened and every model reply, with any reasoning the provider returned.
Nothing in it feeds a decision or a score. The report counts completion
against the entire plan. If the second of three seasons stops early, the
first season keeps its points difference, the second shows the failure and
usage, and the third stays **not started**. Completion is **1/3** and the
command exits with a nonzero status.

The score is the mean of candidate points minus adaptive points. A model
receives a mean and interval only when every planned pair qualifies. The
95% percentile bootstrap resamples seed clusters, keeping clubs together.
Single-seed reports omit the interval. In JSON, `planned` counts scheduled
pairs, `completed` counts finished pairs and `n` counts eligible pairs.
An individual pair can be `eligible` while the overall report is still
ineligible and `mean` and `ci95` are null.

Use a fresh root per comparison. Resume with the same command plus
`--resume`. Changing the model list, order, seeds or run settings requires
a fresh root. A failed optional reflection after match 38 leaves the
football result intact and stops further trials. The report shows the
failure. Resuming the evaluation skips finished seasons, including that
reflection, and continues with the remaining pairs.

Use `--panel dev` for ARS/FUL/IPS on 1–10, or `--panel held` on 1001–1010
only after freezing a comparison. For a single pair use `--seed` and `--club`. `calibrate` runs 70
development seasons including the no-recruitment control. Allow about 400 MB.

## What counts as a decision?

Each assigned decision allows **ten attempts total**. The first legal
submission takes effect immediately, even if it is a poor tactical choice.
After a rejection, the observation stays fixed. The next request contains
`correction.attempt`, `max_attempts`, the previous action in the same squad
numbers and the validation error. Formation errors show the proposed XI
grouped by position, with squad numbers, names where available and the
required counts. This includes the effect of proposed substitutions.
Unavailable selections identify the player and whether they were in the
XI or on the bench. Malformed responses include a bounded
excerpt of the previous response instead. Each retry uses the same spending
checks as the initial request.

Ten rejections end the episode **incomplete and unscored**. No scripted
coach takes over. Provider errors and budget stops are separate from
rejected decisions. Resume after an interruption with `--resume` and the
original settings. Saved rejections in `pending.json` still count toward
the ten attempts. An exhausted episode stays closed. Its model can no longer
qualify, so `evaluate` leaves that model's remaining seasons **not started**
and continues with the next model. Provider errors and budget stops still
pause the whole comparison. Use a fresh root for another run. Historical two-attempt runs keep their original reports and
can still be replayed.

A completed 38-match pair earns the points difference against the separate
adaptive baseline. In `prematch` mode the manager is responsible only for
the kickoff plan. Explicitly delegated stops are excluded from manager
statistics, and fully scripted episodes have no candidate score. Reports
show attempts, first-try validity, rejections and cost. For example, one
legal first choice and one choice accepted on attempt ten produce 11
attempts and 50% first-try validity. Both decisions count in full.
The first-try rate uses decisions with at least one submission, including
an unfinished decision if the manager already submitted an illegal action.

The [adaptive manager](../prem/reference.py) is the reference for scoring
candidates. Version 4 rotates by rating, fitness and form, buys for depth and
starts 4-5-1 with a low press and wide attacks. It replaces injuries,
then from the hour brings on reserves who are clearly better than tired
starters. At 75 minutes it switches to a high press for the rest of the
match regardless of the score. Rival clubs keep their own coaching styles
and touchline rules. Manifests record the reference version, so scores
against different versions are never pooled. The strongest-XI script
selects by rating, holds and skips recruitment. Both scripts see only public
observations. In touchline studies each snapshot gets one response reused
across seeds, compared to holding, with the same scripted touchline rules thereafter.

## Season planning and match reports

Before selecting a team, see the remaining fixtures, venues and short
turnarounds. The last match summary separates 90-minute totals from the
latest interval. Ask for a completed match by week or for the latest meeting
with an opponent, for example `{"notebook":{"op":"report","opponent":"CHE"}}`.
Full reports include both sides’ totals, every shot, incidents, tactical
changes and your players’ minutes and stats.

Each model manager gets a private `manager-notebook.md` for the season.
Every turn includes its full contents in `notebook_text`. The manager can
organize, append, edit, rewrite or clear it at any time. There is no character
cap. Longer notes use more context on every turn. The optional 400-character
next-turn note stays separate. A manager can request full-time reflection
for any match, including the last one.

In **Decisions**, review notebook requests and their results alongside the
action and the play that followed. See the [rules, worked trace and measured
context cost](../manager-notebook.md). Use a fresh results directory for this
policy. Archived runs still replay.
