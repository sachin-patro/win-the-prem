# Win the Prem benchmark

How many league points does an agent add over a scripted manager with the
same squad, budget and fixtures?

[Run with Harbor](harbor_prem/README.md#run-the-official-three-seasons) · [Official results](results/) · [Decision formats](prem/manager_docs/ACTIONS.md)

## Official comparison

| Setting | Value |
| --- | --- |
| Club | Chelsea, with a £100m starting transfer budget |
| Competition | 20 clubs, 38 matchweeks, 380 fixtures |
| Starting state | [2026/27 squads](prem/data/README.md#roster-snapshot) from gameweek 16, with a fresh table and all players healthy |
| Schedule | [Fixed 2026/27 fixtures](prem/data/README.md#fixture-snapshot), including round order and venues |
| Trials | Three independent seasons, using match seeds 1001, 1002 and 1003 |
| Control | Standard preset, full control of selection, tactics, substitutions and transfers |
| Reference | [Adaptive v4](prem/reference.py) |

For each seed, the agent and the reference manager play separate copies of
the season. The other 19 clubs use the same scripted coaching styles in
both copies. Each club plays every opponent home and away. A win earns
three points and a draw earns one. The table breaks ties on goal difference,
then goals scored. Teams still level share a rank.

Only the in-match draws depend on the trial seed. The simulator keys them
by fixture and minute. A different decision can change the result even
with identical draws. Transfers, injuries, form and fatigue
affect later matches. Each new trial resets the entire league and the
manager’s memory.

## What the manager decides

**Transfers.** Before weeks 1 and 20, the manager can enter a window for
up to three rounds of bids, counteroffers and sales. Rival clubs compete
for the same players. Leaving a window is final. Unspent funds carry into
the second window. See the [transfer rules](prem/manager_docs/TRANSFERS.md).

**Before kickoff.** The manager sees the table, fixtures, recent results,
scouting report and squad availability. It picks a starting XI, up to nine
substitutes and a 4-3-3, 4-4-2 or 4-5-1 formation. It can assign positions
explicitly. Tactics control pressing, attacking routes, defensive coverage
and whether a player stays forward for counterattacks.

**During play.** The [engine](prem/match.py) simulates possessions, shots,
goals, fatigue and incidents. At half-time and minutes 60 and 75, the
manager can keep its plan, change tactics, rearrange players or substitute.
Dismissals, forced injuries and late goals that break or restore a tie can
trigger up to two extra stops. Each team may make five substitutions in
three windows plus half-time. A sent-off player cannot be replaced.

**Between decisions.** The agent can keep a [private notebook](manager-notebook.md)
and request reports from completed matches. The live score lists the
managed team first. Event logs use home and away order.

## Scoring

For each seed, subtract the reference manager’s final league points from
the agent’s. The official score is the arithmetic mean of those three
differences. Winning the title earns no bonus points.

A decision allows ten submissions. The first legal action advances play.
A rejected submission leaves the football state unchanged. Ten rejections
end the season without a score. Provider interruptions and budget stops
are reported separately. [Resume](harbor_prem/README.md#resume-a-run)
preserves earlier decisions and rejections.

Each pair requires both managers to finish all 38 matches and the agent
to have assigned decisions. Completion uses all planned pairs as its denominator,
including incomplete and unstarted trials. The aggregate score and paired bootstrap interval
appear only when all three pairs qualify. See [report fields and eligibility](docs/benchmark.md#reading-the-report).

## Verification

Harbor replays the submitted decisions in a separate verifier container.
A saved decision log lets the simulator reproduce the season without
calling the model again. A new live model run can produce different
decisions on the same seeds.

[Engine checks](results/validation/) use separate development scenarios.
The [short checks and stress presets](docs/play.md#play-or-simulate-a-season)
do not count toward the official leaderboard.
