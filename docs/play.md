# Play Win the Prem

Run these commands from the repository root with Python 3.11 or later.
Choose generated 2024/25 squads and schedules or real 2026/27 rosters and
[fixtures](../prem/data/README.md#fixture-snapshot). Both modes simulate transfers and results.
The simulator has no runtime dependencies.

## Quick start

Use Python 3.11 or later to compare two built-in managers over a single season offline. You don’t need an API key, Docker or any extra packages.

```sh
git clone https://github.com/sachin-patro/win-the-prem.git
cd win-the-prem

python3 -m prem evaluate --club CHE --roster 2026-27 --manager strongest --root runs/chelsea
python3 -m prem view runs/chelsea --no-crests
```

Open `runs/chelsea/replay.html`. Under **Fixtures**, select **MW 8** against Tottenham and jump to the eighth minute.

[![Chelsea against Tottenham at 8 minutes. Maxence Lacroix is injured and the manager makes no substitution.](images/chelsea-spurs.png)](images/chelsea-spurs.png)

Maxence Lacroix goes off injured. The **Strongest XI** script makes no substitution, leaving Chelsea with ten men. Open **What happened next** to see how that worked out.

Want to make the substitutions yourself? [Manage Chelsea from your terminal](#manage-chelsea).

## Manage Chelsea

```sh
python3 -m prem season --roster 2026-27 --manager human --club CHE --root runs/current-human
```

The first decision is whether to enter the transfer market. Type
`{"week":1,"enter":true}` to see the players for sale or
`{"week":1,"enter":false}` to move on to team selection. Press Enter
at any prompt to accept the suggested decision. During a match, enter
`h` to hold your plan. See the [transfer rules](../prem/manager_docs/TRANSFERS.md)
and [decision formats](../prem/manager_docs/ACTIONS.md) for examples.

## Try a friendly

```sh
python3 -m prem match --seed 9
python3 -m prem match --snapshot protect
python3 -m prem match --snapshot press --auto
python3 -m prem match --snapshot chase
```

In the friendly you manage Fulham from the first stoppage. Press Enter for the
script's suggestion, enter `h` to hold, or paste a JSON action, for example
`{"stop":"friendly-FUL-BRE@75","cover":"left","press":"low"}` in **protect**.
Use `"subs":[["offID","onID"]]` including the injured ID at a forced stop.
At most five changes in three windows plus half time. If extra stops run out,
the freshest same-role reserve replaces a forced injury if legal. Otherwise
the team plays short. Holding at an injury leaves that position vacant.

The frozen scenarios are actual match states. Regenerate with
`python3 -m prem.scenarios` after changing simulation parameters.

## Current squads · 2026/27

```sh
python3 -m prem squad --club CHE
python3 -m prem squad --club MUN
python3 -m prem evaluate --roster 2026-27 --club MUN --manager strongest --root runs/current-study
python3 -m prem view runs/current-study
```

In season and evaluation prompts, each player's `id` is a short squad number.
The simulator assigns numbers in roster order. These are simulated numbers,
which may differ from official shirts. Call-ups get new
numbers. In a transfer window, players at other clubs have market ids such as
`m12` and get a squad number when they join. Use the squad numbers in
the lineup, on the bench and in substitutions. Match events mark opposing
players with `opp`. The Python league API and replay journals retain the
original IDs so existing results remain reproducible.

Add `--roster 2026-27` to a season or evaluation, including [Codex runs](models.md#play-through-your-chatgpt-subscription).

The [frozen GW16 dataset](../prem/data/README.md) contains 580 players across
20 clubs. Standard uses each club's entire included squad. Thin keeps 16
for the managed club. `--depth` can cap that squad down to 15. All teams start
fresh. Transfers are simulated and emergency youth players are generated.

**544 players use EA Sports FC 27 base ratings.** The remaining 36 use
position-specific reserve medians, marked with an asterisk in the squad
command. See the [data sources and matching rules](../prem/data/README.md)
and [paired match tests](../results/validation/attributes.md). Compare scores within
the same roster version. The pre-FC 27 preview of this roster has a
different manifest and cannot resume under the new ratings.
The default `--roster simulated`, calibration suite and frozen match scenarios
retain the original players and rules.

## Play or simulate a season

```sh
python3 -m prem season --manager human --club FUL --seed 3
python3 -m prem season --manager human --club FUL --seed 3 --resume
python3 -m prem season --manager adaptive --club ARS --seed 2
python3 -m prem replay runs/ARS-standard-2-adaptive-*
```

Use a new `--root` directory for an independent repeat. Ctrl-C pauses a
season. Resume with the original flags plus `--resume`. The decision journal
is authoritative. Resume reconstructs the current fixture from committed
actions and rebuilds the match log. Replay checks observations, matches,
signings and the table without invoking a manager.

The Python interface is `prem.league.League(Scenario(...))`. Call `observe()`,
then the method for its `phase`, which is `submit_window(action)`,
`submit_matchweek(plan)` or `submit_touchline_action(action)`. Each
submission returns the next observation. Rejected actions raise
`prem.football.Invalid` without moving time. The runner keeps play paused while you
correct a rejected submission, up to ten total attempts. Enter accepts the suggested JSON in human
mode. At kickoff submit week, xi, bench, formation
(4-3-3, 4-4-2, 4-5-1), press (low/balanced/high), route (central/wide/direct),
cover (left/center/right/balanced) and outlet (boolean). At a stop send its
stop ID and any changes or hold. Match scores are us first. Events use 0 for
home and 1 for away. Entry counts use the defending side's perspective.

With the 2026/27 roster, [transfer windows](../prem/manager_docs/TRANSFERS.md)
open before weeks 1 and 20. The manager is asked whether to enter, then gets
up to three rounds to bid for players at the other 19 clubs and answer offers
for its own. Fixed rules decide every deal, like a shop that hides its lowest
price. Rival clubs trade by the same rules with [their own budgets](../prem/data/README.md#transfer-prices-and-budgets).
With simulated squads, a kickoff plan in those weeks can instead include `sign`
with one generated player from a short list.

Engine 1.2 supports [named positions](../prem/manager_docs/ACTIONS.md#player-positions)
at kickoff and during play. For example, `"slots":{"RB":"4"}` puts squad
number 4 at right-back. Leave slots out to use deterministic placement.
Reordering a list alone has no tactical effect. Position costs of 0, 1
and 5 effective skill points for primary, alternate and unfamiliar positions
are simulation assumptions. Player ratings stay unchanged.

| Preset | Weeks | Difference from standard |
| --- | --- | --- |
| standard | 38 | Fulham, 24 players, £45m (£100m with 2026/27 squads), normal scouting and availability, 34 fitness recovered per week |
| thin | 38 | Managed club starts with 16 players |
| congested | 38 | All teams recover 21 before weeks 31–36 |
| smoke | 2 | Tool checks only |
| single | 1 | Opening match only, unscored |

Use `--preset`, `--club`, `--depth` (15–30), `--budget` (£m), `--noisy`
or `--injury` (a regular misses weeks 20–23). The default `--control full`
includes transfers in weeks 1 and 20. `live` excludes transfers,
`prematch` also delegates stops to the adaptive script, and `scripted`
delegates everything. All clubs use the same match rules. A low-rated youth
player is called up only when injuries leave no legal formation.
