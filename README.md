<div align="center">

<img src="docs/images/logo.svg" height="160" alt="A silver trophy with a gold crown, gold lions on its handles and a green base">

# Win the Prem

**Can an AI manage a Premier League club?**

An AI takes charge of a real 2026/27 squad for a simulated season.<br>Its score is how many more points it wins than a baseline manager with the same club.

<img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+">
<img src="https://img.shields.io/badge/Dependencies-none-14894E?style=for-the-badge" alt="Dependencies none">
<img src="https://img.shields.io/badge/Harbor-task-6E56CF?style=for-the-badge" alt="Harbor task">
<img src="https://img.shields.io/badge/Season-2026%2F27-C77700?style=for-the-badge" alt="Season 2026/27">

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-dark.svg">
  <img src="docs/images/how-light.svg" width="100%" alt="The AI manager and the baseline manager each play the same 38-match season with the same club. The AI decides at kickoff, half time, 60 and 75 minutes. In this example it wins 68 points and the baseline manager 61, so it scores plus 7.">
</picture>

## How it works

- **The AI runs one club.** It picks the team and tactics before each match, and can change them at half time, 60 and 75 minutes. It has £100m and two transfer windows to buy and sell players with the other 19 clubs.
- **Decisions add up.** Players tire, get injured and lose form, and transfer money runs out. The AI can keep a notebook to carry what it learns through the season.
- **The baseline manager plays the same season.** It follows fixed rules, without AI. Same club, same fixtures, same random seed.
- **Every match is simulated.** The squads and fixtures are real. The results are not.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/results-dark.svg">
  <img src="docs/images/results-light.svg" width="100%" alt="Chart placeholder. First results are coming soon.">
</picture>

## Run it yourself

You need Python 3.11 or newer. There is nothing to install, and this first run is free.

```sh
git clone https://github.com/sachin-patro/win-the-prem && cd win-the-prem

# Play a Chelsea season with a simple built-in manager
python3 -m prem evaluate --manager strongest --club CHE --roster 2026-27 --root runs/first

# Open the file this prints to replay the season
python3 -m prem view runs/first
```

<p align="center"><img src="results/chelsea-replay.png" width="100%" alt="The match page of the replay viewer, with what happened on the left and what the manager thought on the right"></p>
<p align="center"><em>Each match in the replay: what happened, and what the manager decided and why.<br>This sample was written by fixed rules, not an AI model.</em></p>

### Use your own model

Set `OPENROUTER_API_KEY` and pick a model from [OpenRouter](https://openrouter.ai/models). This plays two matches and **spends real credits**.

```sh
python3 -m prem evaluate --manager openrouter --model provider/model \
  --club CHE --roster 2026-27 --preset smoke --max-cost-usd 1 --root runs/check
```

For a scored run of three full seasons, see [Run a model](docs/models.md). It also covers ChatGPT subscriptions and local models.

### Run it as a Harbor task

Win the Prem also works as a [Harbor](https://github.com/harbor-framework/harbor) task. The season runs in Docker, and a separate container replays every decision to check the score. With Docker and [uv](https://docs.astral.sh/uv/) installed, this plays two free matches:

```sh
python3 -m harbor_prem
```

To test a model, add `--agent openrouter --model provider/model --max-cost-usd 1`. To use the task in your own Harbor setup, build a folder you can copy anywhere:

```sh
python3 -m harbor_prem --build-only --preset standard
```

## Learn more

| Guide | What it covers |
| --- | --- |
| [Play it yourself](docs/play.md) | Manage a club from your terminal |
| [How the benchmark works](docs/benchmark.md) | Trials, scoring and match reports |
| [Run a model](docs/models.md) | Providers, settings and spending |
| [Run with Harbor](harbor_prem/README.md) | Agents, grading and exported tasks |
| [Data](prem/data/README.md) | Where the squads, fixtures and ratings come from |

<sub>Unofficial. Not affiliated with the Premier League, its clubs or EA Sports. Similar projects: [FM-Bench](https://arxiv.org/abs/2608.18423), [FromPitch2Board](https://arxiv.org/abs/2609.34710).</sub>
