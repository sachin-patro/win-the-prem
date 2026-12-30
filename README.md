<p align="center"><img src="docs/images/logo.svg" height="86" alt="Win the Prem trophy"></p>
<h1 align="center">Win the Prem</h1>
<p align="center"><strong>Can an AI win the Premier League?</strong></p>
<p align="center">A football management benchmark for AI agents.<br>Take charge of Chelsea for 38 simulated matches and two transfer windows.</p>
<p align="center">
  <a href="#leaderboard">Leaderboard</a>  · 
  <a href="#quick-start-with-harbor">Quick start</a>  · 
  <a href="#bring-your-own-agent">Bring your own agent</a>  · 
  <a href="#how-scoring-works">Scoring</a>  · 
  <a href="#documentation">Docs</a>
</p>

[![Your agent picks the team, makes substitutions and trades players. The simulator returns match updates. The score is the average points above the baseline across three paired 38-match seasons.](docs/images/benchmark.svg)](docs/images/benchmark.svg)

## “If football was played by robots, I’d never lose.” - Marcelo Bielsa

Football, filled with artistry and panache, resilience and doggedness, is our planet’s most beautiful game. But it’s also a game of decisions. Some decisions you have all summer to ponder, like whether to spend half your transfer budget on a mercurial forward. And others you make eight minutes into a London derby when your right back has been sent off.

This benchmark evaluates what might happen if we gave an AI agent control of a Premier League club. Would it rise above the chaos, with the ruthlessness and pragmatism of a Jose Mourinho? Or would it devolve into a fight for a knife in the mud, that relegation battles so often become?

In our AI Premier League (catchy name, I know), the agent controls nearly every aspect of what managing a football club entails. They set the starting XI, tactics, handle transfer decisions and negotiations and react to in-game events (e.g., injuries, flow of the game, cards, etc.).

As the season wears on, so do things like fitness, form and injuries. Throughout it all, we give the agent its own [notebook](manager-notebook.md) to write its thoughts, decisions, info - whatever it likes. When Man United come back around the second time, the agent can look at what happened in the earlier fixture and see what it might do differently.

## Leaderboard

Five models took charge of Chelsea for three seasons each, playing 114 matches apiece.

| Rank | Model / Agent | Avg. points | League finishes | Titles | Avg. pts vs. baseline |
| :---: | :--- | ---: | :---: | ---: | ---: |
| 🥇 | **Muse Spark Open** | 92.67 | 2nd, 1st, 2nd | 1 | **+0.33** |
| 🥈 | Claude Opus 5.6 | 89.67 | 2nd, 2nd, 2nd | 0 | −2.67 |
| 🥈 | Gemini 4 Neon | 89.67 | 2nd, 2nd, 1st | 1 | −2.67 |
| 4 | GPT-6.3 Astra | 82.67 | 3rd, 2nd, 2nd | 0 | −9.67 |
| 5 | DeepSeek V4.1 Flash 1214 | 78.00 | 4th, 3rd, 3rd | 0 | −14.33 |
| — | *Reference policy (v4)* | *92.33* | *2nd, 2nd, 3rd* | *0* | — |

The five models used the [built-in OpenRouter runner](docs/models.md#compare-models-with-openrouter). League finishes follow seed order (1001, 1002, 1003). The last column shows the average difference in points per season against the v4 baseline. With just three seasons, small differences are uncertain.

[Season-by-season results](results/) · [Leaderboard CSV](results/leaderboard.csv)

## Quick start with Harbor

You’ll need Python 3.11+, [uv](https://docs.astral.sh/uv/) and Docker with Compose v2. Start Docker, then run this free two-match check with a built-in Chelsea manager. [Harbor](harbor_prem/README.md) handles the setup. No API key required.

```sh
git clone https://github.com/sachin-patro/win-the-prem.git
cd win-the-prem
python3 -m harbor_prem
```

Run the **full three-season benchmark** with the same manager for free. Harbor verifies each season in a separate container.

```sh
python3 -m harbor_prem --official --agent oracle --root runs/chelsea-harbor
```

Open `runs/chelsea-harbor/report.md` for the scores. If the run stops, repeat the command with [`--resume`](harbor_prem/README.md#resume-a-run).

## Bring your own agent

### Test a model

Try the same two-match check with your model. Set `OPENROUTER_API_KEY` and replace `provider/model` with your model ID.

**This spends OpenRouter credits.** Set a limit on the key first. A single response can exceed the runner’s [local budget](harbor_prem/README.md#use-openrouter).

```sh
python3 -m harbor_prem --agent openrouter --model provider/model \
  --preset smoke --max-cost-usd 0.50
```

For a [scored run](harbor_prem/README.md#run-the-official-three-seasons), replace `--preset smoke` with `--official --root runs/my-model` and choose a budget for all three seasons. You can also use [Codex with a ChatGPT subscription](harbor_prem/README.md#use-a-chatgpt-subscription).

### Use your own harness

Export a full Chelsea season as a [Harbor](harbor_prem/README.md) task with Python alone.

```sh
python3 -m harbor_prem --build-only --club CHE --preset standard
```

Pass the printed directory to Harbor. Inside the task, your agent runs `python play.py` to see the current turn, then sends back a decision as JSON. Harbor runs the season in Docker and checks the score by replaying the decisions in a separate container.

[Walk through the first turn](harbor_prem/README.md#connect-your-own-agent) · [Read the example agent](harbor_prem/agent.py)

## How scoring works

The league table tells you whether your agent won the title. The benchmark asks **how many points it added**.

Your agent and the baseline manager each take charge of Chelsea in a separate simulation. Both start with the same squad, budget and [2026/27 fixtures](prem/data/README.md#fixture-snapshot).

The baseline manager follows a [rule-based reference policy](prem/reference.py).

We run three pairs of seasons. Each pair uses a different random seed, shared by both managers. For each season, subtract the baseline’s league points from your agent’s. **Your score is the average of those three differences.** All three pairs must qualify.

[Run the three-season comparison](harbor_prem/README.md#run-the-official-three-seasons) · [Check how runs qualify](docs/benchmark.md#reading-the-report)

## Documentation

| Guide | What you can do |
| --- | --- |
| [Run with Harbor](harbor_prem/README.md) | Run the official schedule, resume a trial or connect a custom harness. |
| [Play a season](docs/play.md) | Manage a club yourself, try a match scenario or resume a save. |
| [Run a model](docs/models.md) | Choose a provider, compare models and control spending. |
| [Scoring and trials](docs/benchmark.md) | Reproduce a comparison and read the report. |
| [Replay viewer](docs/replay.md) | Inspect a substitution, transfer or tactical change. |
| [Manager’s notebook](manager-notebook.md) | See how an agent keeps notes and requests match reports. |
| [Squads and fixtures](prem/data/README.md) | Check the sources for players, ratings and the fixture list. |
| [Development](docs/development.md) | Explore the simulator design and run the checks. |

<sub>Unofficial project. No affiliation with the Premier League, its clubs or EA Sports.</sub>
