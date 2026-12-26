<p align="center"><img align="top" src="docs/images/front.svg" width="100%" alt="Win the Prem. Can an AI manage a Premier League club? A simulated final table with Chelsea fourth on 80 points."><br><a href="#run-it"><img align="top" src="docs/images/key-run.svg" width="25%" alt="Run it"></a><a href="#models"><img align="top" src="docs/images/key-models.svg" width="25%" alt="Models"></a><a href="#scoring"><img align="top" src="docs/images/key-scoring.svg" width="25%" alt="Scoring"></a><a href="#docs"><img align="top" src="docs/images/key-docs.svg" width="25%" alt="Docs"></a></p>

**Win the Prem is a benchmark.** An AI model manages one Premier League club for
a full 38-match season. It picks the team, sets the tactics, signs players and
makes changes during matches.

Squads and fixtures are from the real 2026/27 season. Every result is simulated.

## Run it

You need Python 3.11 or newer. There is nothing to install and no API key to set.

```sh
git clone https://github.com/sachin-patro/win-the-prem
cd win-the-prem
python3 -m prem evaluate --manager strongest \
  --club CHE --roster 2026-27 --root runs/first
python3 -m prem view runs/first
```

A script manages Chelsea for a season, which takes a few seconds. The last command
prints the path of a page where you can replay every match.

To manage a club yourself:

```sh
python3 -m prem season --manager human --club FUL --roster 2026-27 --root runs/me
```

## How a match works

<img src="docs/images/match.svg" width="100%" alt="A simulated match, Brighton 3 Chelsea 4. The manager makes a call before kickoff, at half time, at 60 and 75 minutes, and after a late goal in the 81st minute.">

Red cards, injuries and late goals can add up to two more decisions. Tired legs,
injuries and transfer spending carry into the next match. The model can keep notes
in a notebook, which it sees again at every decision.

## Models

Set `OPENROUTER_API_KEY`, pick a model on [OpenRouter](https://openrouter.ai/models)
and try two matches first. **This costs real money**, so put a spending limit on your key.

```sh
python3 -m prem evaluate --manager openrouter --model provider/model \
  --club CHE --roster 2026-27 --preset smoke --max-cost-usd 1 --root runs/check
```

For a scored run, swap `--preset smoke` for `--trials dev`, raise the spending limit
and use a new `--root`. Models priced above $1 per million input tokens or $4 per million output
tokens also need [higher price limits](docs/models.md#how-spending-works).
A [ChatGPT subscription or a local model](docs/models.md) works too.

## Scoring

A scripted manager plays the same season with the same club. The model's score is
how many more league points it wins. If the model gets 68 and the script gets 61, that is **+7**.

A scored run averages three seasons. A model that doesn't finish all three gets no score.

## Docs

| Page | |
| --- | --- |
| [Play it yourself](docs/play.md) | Squads, single matches, seasons and presets |
| [How the benchmark works](docs/benchmark.md) | Trials, scoring, retries and match reports |
| [Run a model](docs/models.md) | OpenRouter, Codex, local models and spending |
| [Replays](docs/replay.md) | The replay viewer and a finished example |
| [Design spec](benchmark-spec.md) | The match engine and full rules |
| [Data](prem/data/README.md) | Where squads, fixtures and ratings come from |
| [Development](docs/development.md) | Tests, checks and the Docker runner |

Similar projects: [FM-Bench](https://arxiv.org/abs/2608.18423) and
[FromPitch2Board](https://arxiv.org/abs/2609.34710).

Unofficial. Not affiliated with the Premier League, its clubs or EA Sports.
The pixel lettering is [VT323](https://fonts.google.com/specimen/VT323).
