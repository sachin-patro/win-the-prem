# Watch a season back

![A match in the replay viewer, with what happened on the left and what the manager thought on the right](../results/chelsea-replay.png)

This sample season was written by fixed rules to show the layout, not by an AI model.

[Download a complete example](../results/example.zip), unzip and open
`paired/replay.html` or `touchline/replay.html` in a current browser.
The paired folder also contains the Markdown report and the original
journals for both full seasons.

Generate a standalone HTML file from any run you have saved.

```sh
python3 -m prem view runs/paired
python3 -m prem view runs/touchline
python3 -m prem view runs/panel --pair 3 --output runs/third.html
```

Open the printed path in a browser. The file works offline.

**Season** shows total points against the baseline manager, the run date, cost
and rejected answers, and every match with the agent's plan before kickoff and
the changes it made. Filter the matches by won, drawn or lost.

**Transfers** is a tab beside the season. It lists each window's budget and deals.
Older runs and simulated squads have no market, so they have no tab.

**Match** tells the match in order, in two columns. The left shows what happened
in each stretch of play. The right shows what the manager decided next, its
one-sentence reason, who it swapped and what it wrote in its notebook.

Each decision has more behind it:

- **Full reasoning**: every reply in order, including rejected answers.
- **What it saw**: the situation it was given, including each player's fitness.
- **Lineup**: the team it picked, before kickoff only.
- **Notebook**: the whole notebook at that moment, with this turn's edits marked.
- **Raw data**: the exact input and answers.

The left and right arrow keys move between matches.

Full reasoning appears only when the model's provider returns it. Runs without
a `trace.jsonl` file have no reasoning or run date.

`prem view` downloads club crests from the Premier League's website once and
keeps them in your user cache. The crests belong to the clubs and are not part
of this repository. Add `--no-crests` to show club codes and make no requests.

For a single season, pass its run folder directly. `--pair` is one-based.
