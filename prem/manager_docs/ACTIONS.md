# Decision format

Submit one JSON action for the current `phase`. Each player's `id` is a
squad number. Use the numbers shown in this simulation, quoted as strings.
They stay with the player across matches. The examples are illustrative.
Copy the week and stop from your observation.

## Before kickoff (`prematch`)

Include `week`, `formation`, `xi`, `bench`, `press`, `route`, `cover` and
`outlet`. Optionally include `sign` with one affordable market number.

- Pick 11 available players, including one G. The formation gives the exact
  D, M and F counts in order. Choose `4-3-3`, `4-4-2` or `4-5-1`.
- Pick zero to nine other available players for the bench. Use each number once across both lists.

```json
{"week":1,"formation":"4-4-2","xi":["1","2","3","4","5","6","7","8","9","10","11"],"bench":["12","13"],"press":"balanced","route":"central","cover":"balanced","outlet":false}
```

## Player positions

You may add `"slots":{"RB":"4","LW":"8"}` to a kickoff or change action.
Map any number of formation slots to distinct players in your resulting XI.
Use the numbers in the observation. Assign only a goalkeeper to GK.
You may move outfield players across lines explicitly. Unassigned players
must fit the remaining slots by broad role (G, D, M, F).

- 4-3-3 uses GK LB LCB RCB RB LCM CDM RCM LW ST RW.
- 4-4-2 uses GK LB LCB RCB RB LM LCM RCM RM LS RS.
- 4-5-1 uses GK LB LCB RCB RB LM LCM CAM RCM RM ST.

The first entry in `positions` is primary. Other entries are alternates.
LCB and RCB use CB, LCM and RCM use CM, LS and RS use ST. Effective
skill costs are 0 for primary, 1 for alternate and 5 for other positions.
With no position data, use the broad role at no cost or another line at 5.
Without explicit slots, assignments minimize these costs within each line,
keeping existing slots where possible. List order never chooses positions.
Live players show `slot`, current `role` and `position_penalty`.
When substituting, assign slots to the players who will be on the pitch.

## During a match (`touchline`)

Always copy the exact `stop` ID. To hold, include only `stop` and `hold`.

```json
{"stop":"01-CHE-FUL@45","hold":true}
```

To change the plan, omit `hold`. Include at least one tactical change,
formation change, slot assignment or substitution. Each pair in `subs` is [outgoing, incoming].
Use outgoing IDs from `xi` or `forced` and incoming IDs from `bench`.
The resulting lineup must fit the formation, including any vacancies.

```json
{"stop":"01-CHE-FUL@60","subs":[["7","13"]],"route":"wide"}
```
