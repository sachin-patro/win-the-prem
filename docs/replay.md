# Replay a season

![Chelsea replay with the running match feed, formation and manager’s decision](../results/examples/chelsea-replay.png)

This sample season was written by fixed rules to show the layout, not by an AI model.

[Download a complete example](../results/examples/example.zip), unzip and open
`paired/replay.html` or `touchline/replay.html` in a current browser.
The paired folder also contains the Markdown report and the original
journals for both full seasons.

To replay the [quick start](play.md#quick-start), run `python3 -m prem view runs/chelsea --no-crests`.
The following examples use the [other evaluations](benchmark.md#other-evaluations).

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
