# Run a model

Start with a free check of the model interface. The `fake` manager returns scripted replies locally.

```sh
python3 -m prem evaluate --manager fake --club CHE --roster 2026-27 --preset single --root runs/offline-check
```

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
and `touchline` for one model at a time, and with [Harbor](../harbor_prem/README.md#use-openrouter).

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
PREM_BASE_URL=http://127.0.0.1:8000/v1 python3 -m prem evaluate --manager model --model local-model --club CHE --roster 2026-27 --preset smoke --root runs/local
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

## Play through your ChatGPT subscription

Install the [Codex CLI](https://developers.openai.com/codex/cli/) and sign in
with ChatGPT via `codex login`. Check `codex login status`. Start small.

```sh
python3 -m prem touchline --manager codex --root runs/codex-stops
python3 -m prem evaluate --manager codex --club CHE --roster 2026-27 --preset smoke --root runs/codex-smoke
python3 -m prem evaluate --manager codex --club MUN --roster 2026-27 --root runs/united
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
