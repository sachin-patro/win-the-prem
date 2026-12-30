# Run Win the Prem with Harbor

Harbor runs a season in Docker and grades it in a separate container. The
regular `python3 -m prem` commands work independently. These instructions
use Python 3.11+, uv (`uvx`), and a running Docker daemon with Compose v2.
Run the commands at the repository root. The launcher uses Harbor 0.31.0
without modifying your global install. The first run downloads dependencies
and a Python image.

## Start with a free check

```sh
python3 -m harbor_prem
```

This runs a two-match Chelsea smoke test. The launcher runs the strongest-XI
oracle on the host so it can save every turn. This script picks a strong
available lineup and holds its plan. It has no knowledge of future results. The default
roster is 2026/27 and the default seed is 1. Smoke tests only measure completion.

For a complete scored season, run

```sh
python3 -m harbor_prem --club MUN --preset standard --agent oracle
```

The same command supports `--preset thin`, `--preset congested`, the original
`--roster simulated` and `--seed N`. Use `--agent offline` to exercise the
host agent loop with the deterministic adaptive policy, or `--agent nop`
to check that doing nothing receives no credit.

## Run the official three seasons

```sh
python3 -m harbor_prem --official --agent oracle --root runs/chelsea-harbor
```

This free example plays Chelsea on the standard 2026/27 schedule. Each
seed (1001, 1002, 1003) starts a fresh 38-match season, including a new
notebook. The verifier runs a separate adaptive baseline on the same seed.
Replace `--agent oracle` with [Codex](#use-a-chatgpt-subscription) or
[OpenRouter](#use-openrouter) and its model flags to evaluate one model.
Use a new root for each experiment.

Open `report.md` or `report.json` under the root. Each pair shows its
status, saved turns, usage and verified points difference. The native
scorer subtracts adaptive points from candidate points. The mean and 95%
paired bootstrap interval appear only when **all three pairs qualify**.
For example, if the second trial stops, the first keeps its score, the
second is incomplete and the third stays unstarted. Completion is 1/3,
`mean` and `ci95` are null and the command exits nonzero.

## Resume a run

After a rate limit clears, a provider outage ends or the launcher stops,
repeat the command with the same flags and add `--resume`.

```sh
python3 -m harbor_prem --official --agent oracle --root runs/chelsea-harbor --resume
```

This also works for one season with `oracle`, `offline`, `codex` or
`openrouter`. If you omitted `--root`, pass the printed run directory on
resume. Keep the **whole directory**, including `checkpoint.json`, the
generated tasks, jobs and any OpenRouter ledger. Use a local filesystem
with file locking. Let an existing agent finish or stop before resuming.
Changed tasks, models, agents, schedules or price ceilings require a new
run. Old launches without checkpoints, standalone Harbor CLI runs,
`--build-only` exports and `nop` checks cannot resume this way.

The host saves each reply atomically before submission. A new Harbor job
replays saved packets against matching public observations without asking
the model again. This restores notebook requests, corrections, rejected
attempts, notes and accepted decisions. The independent verifier still
checks the complete journal from turn one. Verified trials are skipped.
Ten rejected attempts close the season and stop the batch permanently.

A request interrupted before its reply was saved may need another call.
OpenRouter retains the original charge or reservation. A hard stop can
leave the reports behind the checkpoint until the next resume. Keep
checkpoints private, just like raw trial artifacts.

## Run a standalone task through Harbor

Build a self-contained task with a frozen copy of the engine, roster and
scenario. The build step prints the task directory and needs only Python.
The example uses the pinned CLI. With the same Harbor version installed,
you can use `harbor` directly in place of `uvx --from harbor==0.31.0 harbor`.

```sh
task=$(python3 -m harbor_prem --build-only --club CHE --preset standard)
uvx --from harbor==0.31.0 harbor lint "$task"
uvx --from harbor==0.31.0 harbor run -p "$task" --env docker -a oracle --jobs-dir runs/harbor/jobs
```

The generated directory is portable to another Docker host. Give Harbor
the **generated directory**, since the source template lacks the frozen
engine and settings. The agent workspace contains `play.py` and the task
instructions describe the JSON observation and submission protocol. A custom
Harbor agent can call the same commands via `environment.exec`. The workspace
and simulation communicate over a private Compose network. An agent that
needs an external model should call it from the host. The supplied host
agents require this checkout on the Python import path, which the launcher
sets automatically.

Task v8 packages the same engine and scenario for the episode and verifier.
The default 2026/27 task includes the five season CSVs in both copies.
Use `--roster simulated` to generate squads and fixtures without those files.
Only the verifier carries the replay viewer and Archivo fonts. Keep the
included MIT license and third-party notices with the task.

The task release is version 8.0.0. The manager protocol is `harbor-v8`.
The engine records its own version in each run manifest.

### Connect your own agent

Use [OfflineAgent](agent.py) as a working example. Its `run` method calls
`environment.exec` in the task workspace. Start with `python play.py`.
Read the JSON it prints, including `turn`, `observation` and any `correction`.

For example, at the opening transfer window, check that the observation
has `phase` set to `window` and `window.stage` set to `enter`. If this is
turn 1 of week 1, this command asks to see the market.

```sh
python play.py '{"turn":1,"action":{"week":1,"enter":true}}'
```

The response includes the next turn. Use that number for the next
submission, even after a rejected action. Read the generated `ACTIONS.md`
for the format of bids, lineups and substitutions. Continue until `done`
is true. Harbor then verifies the saved decisions independently.

## Edit the manager brief

[BRIEF.md](../prem/manager_docs/BRIEF.md) is the shared assignment template.
The generator fills in the club, roster and match count. Edit the football
rules in [RULES.md](../prem/manager_docs/RULES.md), the action contract in
[ACTIONS.md](../prem/manager_docs/ACTIONS.md), and field definitions in
[GLOSSARY.md](../prem/manager_docs/GLOSSARY.md). Build a new task after edits.

The Harbor shell instructions live in [instruction.md](task/instruction.md).
The host agent takes the assignment above the workspace heading and reads
the reference files from that task. Local model runs use the same materials.
The structured adapters request one JSON reply per call. The shell
agent sees the commands for interacting with the workspace instead.

The manager receives the full [manager’s notebook](../manager-notebook.md)
in `notebook_text` every turn. To add a reminder, send
`{"turn":2,"notebook":{"op":"append","text":"Check fitness."}}` with the
current turn. The new text appears alongside the receipt in the next prompt.
The sidecar
owns the Markdown document, completed match reports and operation history.
For a previous meeting use `{"turn":2,"notebook":{"op":"report","opponent":"CHE"}}`
with the actual turn number and opponent. Check `notebook_status` each turn.
The verifier reconstructs reports and edits from the original submissions.
Rebuild exported tasks for this protocol before using the updated host agent.

## Use a ChatGPT subscription

Install Codex CLI and sign in on the host using `codex login`. Check that
`codex login status` reports ChatGPT. The next command uses subscription
allowance for two matches.

```sh
python3 -m harbor_prem --agent codex --club CHE --preset smoke
```

Use `--model MODEL_ID` to choose a model available to your Codex account.
Omit the flag to keep the Codex default. Use `--preset standard` for all 38
matches, which can require 152–228 decisions with up to ten attempts per
decision. Pin the model for a resumable comparison.

This option selects the project's custom Harbor agent. It calls the existing
subscription-only Codex adapter on the host with the public observation,
full notebook, previous note, requested results and any validation error. The CLI
runs without shell tools.
The launcher strips API key overrides, and the adapter rejects API-key login.
No Codex profile is mounted in Docker. Harbor's built-in `-a codex` uses a
different setup.

## Use OpenRouter

Set `OPENROUTER_API_KEY` on the host and configure a key credit limit before
running. This example spends OpenRouter credits. Replace the placeholder
with one text model that supports JSON output.

```sh
python3 -m harbor_prem --agent openrouter --model provider/model \
  --club CHE --preset smoke --max-cost-usd 0.50
```

The host agent uses the same [price and spending checks](../docs/models.md#how-spending-works)
as the local runner. The key stays out of the task, Docker containers and
verifier. One `--max-cost-usd` limit covers **all seeds and resumes** under
the root. Repeat the limit on resume. Increase it only if you intend to
allow more spending. The original `openrouter.sqlite3` ledger is required.
The root report totals all attempts, separating reported USD from unresolved
reservations, including failed calls. Each Harbor job reports only the tokens
and cost incurred during that execution. Replaying saved replies adds no
charges. See `openrouter-usage.json` for individual requests. A long reply
can exceed the local limit, so keep a provider-side cap in place.
Codex uses subscription allowance and reports no USD amount.

The launcher passes its Python certificate bundle or directory to Harbor
for HTTPS verification. If neither is available, it uses `certifi` when
installed. Set `SSL_CERT_FILE` or `SSL_CERT_DIR` to use a custom trust store.
These settings take precedence. TLS verification stays enabled.

## Results and verification

The launcher prints the replay path after verification. Open the file in
a browser. Each launch attempt has its own job under `<root>/jobs/`.
Within the trial folder, look for these files.

- `artifacts/episode/` holds the simulation's original attempts and journals.
- `verifier/study/` holds the rebuilt candidate, adaptive comparison, reports
  and standalone `replay.html`.
- `verifier/reward.json` contains `completed` (0 or 1). Only a completed
  38-match season also earns `points_above_adaptive`, the signed difference
  in league points. A value of −5 means the manager finished five points
  behind the adaptive manager.

The verifier runs with Docker networking disabled. It uses its own copy of
the scenario and engine, applies the recorded attempts including invalid
submissions, and compares the manifest, decisions, match events and final
result byte for byte. It then plays the adaptive baseline on the same seed.
Use `--preset single` for one match or `--preset smoke` for two. Both are
unscored and use the same decision rules as a full season. A manager has
ten total attempts per decision. On rejection the match stays paused,
and the next turn includes the latest attempt and validation feedback.
The first legal choice advances play. Ten rejections end the episode
without a scripted takeover. The verifier checks the ten submissions and
unfinished decision, returns `completed: 0`, and omits the points metric.
The report records the stop, attempts, first-try validity and usage.
A completed trial has an HTML replay. An exhausted trial has a diagnostic
report and no completed replay. Provider failures stop the host agent
separately from decision rejections.

An empty or broken attempt journal or a replay mismatch gets no credit.
Missing infrastructure files and unexpected verifier errors fail the trial
without emitting a reward. Agent-reported usage is diagnostic only.
Keep raw artifacts private during an evaluation because they include the
seed and full game state.
