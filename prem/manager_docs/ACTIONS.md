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

## During a match (`touchline`)

Always copy the exact `stop` ID. To hold, include only `stop` and `hold`.

```json
{"stop":"01-CHE-FUL@45","hold":true}
```

To change the plan, omit `hold`. Include at least one tactical change,
formation change or substitution. Each pair in `subs` is [outgoing, incoming].
Use outgoing IDs from `xi` or `forced` and incoming IDs from `bench`.
The resulting lineup must fit the formation, including any vacancies.

```json
{"stop":"01-CHE-FUL@60","subs":[["7","13"]],"route":"wide"}
```
