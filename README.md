# Win the Prem

Local Python simulator for the [club management benchmark](benchmark-spec.md).
Choose generated 2024/25 squads and schedules or real 2026/27 rosters and
[fixtures](prem/data/README.md#fixture-snapshot). Both modes simulate transfers and results.
Use Python 3.11+ from this checkout.

## Quick start with Harbor

We recommend [Harbor](harbor_prem/README.md) for the benchmark. Install uv
(`uvx`) and start Docker with Compose v2. Run two Chelsea matches for free
with the scripted manager. No model or API key is needed.

```sh
python3 -m harbor_prem
```

Run the full official schedule with the same free manager. Harbor verifies
each 38-match Chelsea season independently against the adaptive baseline
using the 2026/27 roster, standard preset and seeds 1001, 1002 and 1003.

```sh
python3 -m harbor_prem --official --agent oracle --root runs/chelsea-harbor
```

Open `runs/chelsea-harbor/report.md` for the results. After an interruption,
repeat the command with `--resume`. The [Harbor guide](harbor_prem/README.md)
covers costs, model agents, checkpoints and standalone tasks.

## Play locally

The native Python simulator has no runtime dependencies.

[Feature ideas and managerial challenges](IDEAS.md)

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

## Current squads · 2026/27

```sh
python3 -m prem squad --club CHE
python3 -m prem squad --club MUN
python3 -m prem season --roster 2026-27 --manager human --club CHE --root runs/current-human
python3 -m prem evaluate --roster 2026-27 --club MUN --manager strongest --root runs/current-study
python3 -m prem view runs/current-study
```

In season and evaluation prompts, each player's `id` is a short squad number.
The simulator assigns numbers in roster order. These are simulated numbers,
which may differ from official shirts. Call-ups get new
numbers. In a transfer window, players at other clubs have market ids such as
`m12` and get a squad number when they join. Use the squad numbers in
the lineup, on the bench and in substitutions. Match events mark opposing
players with `opp`. The Python league API and replay journals retain the
original IDs so existing results remain reproducible.

Add `--roster 2026-27` to a season or evaluation, including Codex runs.
For example, this uses your signed-in Codex allowance for a two-week check.

```sh
python3 -m prem evaluate --manager codex --roster 2026-27 --club CHE --preset smoke --root runs/current-chelsea
```

The [frozen GW16 dataset](prem/data/README.md) contains 580 players across
20 clubs. Standard uses each club's entire included squad. Thin keeps 16
for the managed club. `--depth` can cap that squad down to 15. All teams start
fresh. Transfers are simulated and emergency youth players are generated.

**544 players use EA Sports FC 27 base ratings.** The remaining 36 use
position-specific reserve medians, marked with an asterisk in the squad
command. See the [data sources and matching rules](prem/data/README.md)
and [paired match tests](results/attributes.md). Compare scores within
the same roster version. The pre-FC 27 preview of this roster has a
different manifest and cannot resume under the new ratings.
The default `--roster simulated`, calibration suite and frozen match scenarios
retain the original players and rules.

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
then the method for its `phase`, which is `submit_window(action)`,
`submit_matchweek(plan)` or `submit_touchline_action(action)`. Each
submission returns the next observation. Rejected actions raise
`prem.football.Invalid` without moving time. The runner keeps play paused while you
correct a rejected submission, up to ten total attempts. Enter accepts the suggested JSON in human
mode. At kickoff submit week, xi, bench, formation
(4-3-3, 4-4-2, 4-5-1), press (low/balanced/high), route (central/wide/direct),
cover (left/center/right/balanced) and outlet (boolean). At a stop send its
stop ID and any changes or hold. Match scores are us first. Events use 0 for
home and 1 for away. Entry counts use the defending side's perspective.

With the 2026/27 roster, [transfer windows](prem/manager_docs/TRANSFERS.md)
open before weeks 1 and 20. The manager is asked whether to enter, then gets
up to three rounds to bid for players at the other 19 clubs and answer offers
for its own. Fixed rules decide every deal, like a shop that hides its lowest
price. Rival clubs trade by the same rules with [their own budgets](prem/data/README.md#transfer-prices-and-budgets).
With simulated squads, a kickoff plan in those weeks can instead include `sign`
with one generated player from a short list.

Engine 1.2 supports [named positions](prem/manager_docs/ACTIONS.md#player-positions)
at kickoff and during play. For example, `"slots":{"RB":"4"}` puts squad
number 4 at right-back. Leave slots out to use deterministic placement.
Reordering a list alone has no tactical effect. Position costs of 0, 1
and 5 effective skill points for primary, alternate and unfamiliar positions
are simulation assumptions. Player ratings stay unchanged.

| Preset | Weeks | Difference from standard |
| --- | --- | --- |
| standard | 38 | Fulham, 24 players, £45m (£100m with 2026/27 squads), normal scouting and availability, 34 fitness recovered per week |
| thin | 38 | Managed club starts with 16 players |
| congested | 38 | All teams recover 21 before weeks 31–36 |
| smoke | 2 | Tool checks only |
| single | 1 | Opening match only, unscored |

Use `--preset`, `--club`, `--depth` (15–30), `--budget` (£m), `--noisy`
or `--injury` (a regular misses weeks 20–23). The default `--control full`
includes transfers in weeks 1 and 20. `live` excludes transfers,
`prematch` also delegates stops to the adaptive script, and `scripted`
delegates everything. All clubs use the same match rules. A low-rated youth
player is called up only when injuries leave no legal formation.

## Benchmark

### One club, three seasons

Run a complete offline development comparison with Fulham. The strongest-XI
script plays three fresh seasons, each paired with a separate adaptive season.

```sh
python3 -m prem evaluate --roster 2026-27 --club FUL --trials dev --manager strongest --root runs/ful-trials
python3 -m prem view runs/ful-trials --pair 2
```

Use `--manager fake` with a fresh root to test the model interface offline.
For a [multi-model comparison](#compare-models-with-openrouter), replace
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

### Other evaluations

[Frozen engine 1.2 validation](results/validation.md) · [Disciplinary calibration](results/discipline.md) · [Benchmark quality audit](results/quality.md) · [Development results, uncertainty and example decisions](results/README.md)

```sh
python3 -m prem evaluate --manager strongest --root runs/paired
python3 -m prem evaluate --manager fake --root runs/offline
python3 -m prem touchline --count 100
python3 -m prem calibrate --root runs/dev
python3 -m prem evaluate --panel dev --root runs/panel
```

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

### What counts as a decision?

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

The [adaptive manager](prem/reference.py) is the reference for scoring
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

### Season planning and match reports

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
context cost](manager-notebook.md). Use a fresh results directory for this
policy. Archived runs still replay.

## Compare models with OpenRouter

Give each model the same club, roster, seed and schedule in its own simulation.
Each plays against scripted opponents and gets a paired adaptive baseline.
Use `--preset single` for one match or `--preset smoke` for two matches.
Only completed 38-match pairs with assigned decisions earn a score.

**These commands spend OpenRouter credits.** Set a [key credit limit](https://openrouter.ai/docs/api_reference/limits)
first and supply `OPENROUTER_API_KEY` through your environment. Keep keys out
of command arguments and results. Replace the example IDs with text models
that support JSON output. The example shares a $1 local limit across both.

```sh
python3 -m prem evaluate --manager openrouter \
  --model provider/model-a --model provider/model-b \
  --club CHE --roster 2026-27 --seed 1 --preset smoke \
  --max-cost-usd 1 --root runs/chelsea-smoke
```

Open `runs/chelsea-smoke/comparison.md` for points, position, model usage
and links to each paired report. Both `comparison.md` and `comparison.json`
include every scheduled model and seed, even if the budget runs out before
a model starts. Each JSON row includes its model's `summary`. League rank
refers to the club's position. Model ranks appear only when all models
qualify, with equal means sharing a rank. Pass a model's report directory to
`python3 -m prem view` to generate its replay. With a single `--model` the
report is directly under `--root`. The same manager works with `season`
and `touchline` for one model at a time, and with [Harbor](harbor_prem/README.md#use-openrouter).

### How spending works

- `--max-cost-usd` is required. The local ledger counts all models, attempts
  and corrections under the same `--root`. Use a fresh folder for a new
  experiment. The existing `--budget` controls football transfers.
- The runner sets [provider price ceilings](https://openrouter.ai/docs/guides/routing/provider-selection)
  of $1 per million input tokens and $4 per million output tokens by default.
  Set `--input-price-limit` and `--output-price-limit` to change them. Per-request
  fees and provider fallback are disabled. Requests stop if no route qualifies.
- Before each request the runner reserves one input token per serialized
  message byte plus 1,024 tokens of overhead and 800 output tokens. Replies
  have no length limit, so one long reply can pass `--max-cost-usd` before the
  next request is stopped. It reconciles this estimate against
  [reported usage](https://openrouter.ai/docs/guides/guides/usage-accounting).
  Tokenization and final charges can vary. The local check can stop early
  or underestimate a charge, so keep the provider-side limit in place.
- A timeout or unknown charge retains the reservation. Provider failures
  and budget stops end the run without inventing a manager decision.
  For `season` or `evaluate`, repeat the original command with `--resume`
  and the same folder, models and rates. Raise the total limit only if
  intended. The ledger in `openrouter.sqlite3` carries prior charges forward.
- `openrouter-usage.json` lists each request, time in milliseconds, tokens,
  reported USD costs, outstanding reservations and totals by match and model.
  In individual attempts, `reserved` is the original estimate. In totals it
  includes only unresolved attempts. Keep this file with the run for review.

## Optional OpenAI-compatible client

`fake` uses the same adapter offline, returning scripted choices with zero
tokens and cost. Run the fake test before connecting a local Chat Completions
server. Only use an endpoint you intend to call. Set `PREM_API_KEY` separately
if required. Sending requests to paid endpoints can incur charges.

```sh
PREM_BASE_URL=http://127.0.0.1:8000/v1 python3 -m prem evaluate --manager model --model local-model --preset smoke --root runs/local
```

The adapter sends the public state, task prompt, complete notebook, next-turn
note, latest rejection and any requested results at this stop.
Each response contains a football action with an optional note or a notebook
request. Each attempt and notebook request uses one call. Allow up to ten
football attempts per decision. Football actions and optional requests share
3,344 calls per full season (684 with prematch control). Unused attempts
become available for later requests. When
`notebook_status.action_required` is true, submit a football action.
The adapter sets no output token limit, so the provider's own maximum applies.
Calls time out after 600s. A season has 152 scheduled decisions and up to 76
extras. Provider failures stop the run and are recorded separately.
Usage depends on the server returning total_tokens and optionally cost.
Do not send the operator manifest, seed or replay files to a manager.

## Replay viewer

![Chelsea replay with the running match feed, formation and manager’s decision](results/chelsea-replay.png)

This sample season was written by fixed rules to show the layout, not by an AI model.

[Download a complete example](results/example.zip), unzip and open
`paired/replay.html` or `touchline/replay.html` in a current browser.
The paired folder also contains the Markdown report and the original
journals for both full seasons.

Generate a standalone HTML file from any of the runs above.

```sh
python3 -m prem view runs/paired
python3 -m prem view runs/touchline
python3 -m prem view runs/panel --pair 3 --output runs/third.html
```

Open the printed path in a current browser. Everything needed for playback
is in the file. Opening a replay makes no model calls. The viewer starts in
light mode. Use the sun or moon in the header to change the theme.

**Season** opens with the finish, points, record and, for a paired run, the
gap to the baseline. Select a matchweek on the position or points chart to see
that week's result, scorers and standings. Select a scorer to jump to the
goal. **Run details** explains scoring, rejected answers and costs.

**Replay season** plays from the first decision through the fixtures. You can
also open a match from **Fixtures** or revisit a
negotiation from **Transfers**. **Squad** shows fitness at kickoff and starts
and goals through the selected matchweek.

In the replay, the managed club is always on the left, even away from home.
Play or pause, change the speed, drag the clock or use the left and right
arrow keys to step between decisions. Click a match feed entry to return to
that minute. **Full log** shows the events so far. Save descriptions use the
opposing goalkeeper on the pitch when one can be identified.

The headline describes the accepted action. The manager’s note quotes the
recorded reason, falling back to its saved note on older runs. Scripted
decisions are labelled. Open **What it saw** for the context at the time or
**What happened next** for the stretch until the next decision. Where
available, inspect the lineup, full reasoning, notebook edits and raw data.

Full reasoning appears only when the model's provider returns it. Runs without
a `trace.jsonl` file have no reasoning or run date.

`prem view` downloads club crests from the Premier League's website once and
keeps them in your user cache. The crests belong to the clubs and are not part
of this repository. Add `--no-crests` to show club codes and make no requests.

For a single season, pass its run folder directly. `--pair` is one-based.

## Play through your ChatGPT subscription

Install the [Codex CLI](https://developers.openai.com/codex/cli/) and sign in
with ChatGPT via `codex login`. Check `codex login status`. Start small.

```sh
python3 -m prem touchline --manager codex --root runs/codex-stops
python3 -m prem evaluate --manager codex --club CHE --preset smoke --root runs/chelsea-smoke
python3 -m prem evaluate --manager codex --club MUN --root runs/united
python3 -m prem view runs/united
```

The first command requests one choice per saved scenario and simulates 100
continuations per choice locally. The smoke preset plays two weeks. The
United command plays all 38. Add `--model MODEL_ID` for a Codex model your
account supports. Otherwise the CLI selects its default. Pin the model for
comparisons. `season --manager codex` runs a single unpaired season.

The [non-interactive CLI](https://developers.openai.com/codex/noninteractive/)
runs once per attempt or notebook request in an ephemeral read-only temporary
directory with shell and web search disabled. The adapter supplies the football
prompt, current observation, full notebook, short note, requested results, latest
rejection and response schema. It requires ChatGPT login and excludes API keys
from the subprocess environment.
It uses low reasoning effort, the CLI's output limits and a 120-second timeout.
Subscription usage limits apply. Reported tokens include CLI overhead and
cached input. A full season may use a substantial share of your allowance.
If interrupted, repeat the same season or evaluation command with `--resume`.

## Pull request checks

Pull requests and pushes to main run Ruff, offline tests on Python 3.11 and
3.14, and a deterministic rebuild of the three saved scenarios. CI uses no
model credentials. Run the same checks from a clean working tree.

```sh
uvx ruff@0.17.8 check .
uvx ruff@0.17.8 format --check .
python3 -m unittest discover -v
python3 -m prem.scenarios
git diff --exit-code -- prem/snapshots
```
