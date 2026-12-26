![Win the Prem. Can an AI manage a Premier League club?](docs/images/banner.svg)

**A benchmark where an AI model manages one Premier League club for a full 38-match season.**

The model picks the team, sets the tactics, signs players and reacts from the
touchline. Its score is the league points it wins above a scripted manager
given the same club, the same fixtures and the same random seed.

![One matchweek: pick a team, make changes at 45, 60 and 75 minutes, then read the report at full time](docs/images/match.svg)

- **Real squads, real fixtures.** All 20 clubs, 580 players and 380 matches of the 2026/27 season. Every result is simulated.
- **Choices carry over.** Fatigue, injuries, form and transfer money follow the club from week to week.
- **The model keeps a notebook.** It can write down what it learns and read it back before every decision.
- **Every season can be replayed.** Go back to any match and see what the model chose and what happened next.

## Quickstart

You need Python 3.11 or newer. There is nothing else to install, and this run needs no API key.

```sh
git clone https://github.com/sachin-patro/win-the-prem
cd win-the-prem
python3 -m prem evaluate --manager strongest \
  --club CHE --roster 2026-27 --root runs/first
python3 -m prem view runs/first
```

This plays two Chelsea seasons in a few seconds: one with a simple script that
always picks its strongest team, one with the scripted manager it is scored against.
Open the printed file in your browser to watch them back.

![A match in the replay viewer, with goals, cards, injuries and tactical changes](docs/images/replay.png)

## Put a model in charge

Set `OPENROUTER_API_KEY`, choose a model from [OpenRouter](https://openrouter.ai/models)
and start with a two-match check. **This spends real credits**, so put a limit on your key first.

```sh
python3 -m prem evaluate --manager openrouter --model provider/model \
  --club CHE --roster 2026-27 --preset smoke --max-cost-usd 1 --root runs/check
```

For a scored run, replace `--preset smoke` with `--trials dev`, raise the
spending limit and use a new `--root`. The model then plays three full seasons.
Models that cost more than $1 per million input tokens or $4 per million output
tokens also need [higher price limits](docs/models.md#how-spending-works).
You can also use [a ChatGPT subscription or a local model](docs/models.md).

Or take the job yourself:

```sh
python3 -m prem season --manager human --club FUL --roster 2026-27 --root runs/me
```

## Scoring

Suppose the model finishes on 68 points and the scripted manager finishes on
61 with the same club. The model scores **+7**. A full result is the average over three
seasons. If the model fails to finish any of them, it gets no score.

## Documentation

| Guide | What it covers |
| --- | --- |
| [Play it yourself](docs/play.md) | Squads, single matches, full seasons and presets |
| [How the benchmark works](docs/benchmark.md) | Trials, scoring, retries and match reports |
| [Run a model](docs/models.md) | OpenRouter, Codex, local models and spending |
| [Watch a season back](docs/replay.md) | The replay viewer and a downloadable example |
| [Design spec](benchmark-spec.md) | The match engine and the full rules |
| [Data](prem/data/README.md) | Where the squads, fixtures and ratings come from |
| [Development](docs/development.md) | Tests, checks and the Docker runner |

## Related work

[FM-Bench](https://arxiv.org/abs/2608.18423) has agents run a club in a fictional
league for 20 years. [FromPitch2Board](https://arxiv.org/abs/2609.34710) tests
agents over one to ten seasons in Openfoot Manager.

---

An unofficial project, not affiliated with the Premier League, its clubs or EA Sports.
