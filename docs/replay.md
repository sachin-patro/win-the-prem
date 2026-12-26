# Watch a season back

![Chelsea season overview with the 2026/27 squads](../results/chelsea-replay.png)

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

Open the printed path in a browser. The file works offline. The overview
shows one manager’s season. Click the chart or a result to open a match.
Scores in the list put your club first. The scoreboard puts the home team
first. Use **Compare managers** to see both runs side by side.

- **Highlights** follows the match clock. Expand match stats or all events for more detail.
- **Decisions** shows the manager’s choice and what followed. Open technical details to inspect the exact input and submitted action.
- **Lineups** shows who was on the pitch at the selected minute.
- **Table** and **Club** show standings, signings and injury news through the selected week.

Open **Simulation details** for manager descriptions, run settings and model
usage. For a single season, pass its run folder directly. `--pair` is one-based.
Regenerate an older replay with `python3 -m prem view` to update its layout without replaying the season.
