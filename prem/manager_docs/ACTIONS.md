# Decision format

Submit one JSON action for the current `phase`. IDs are strings. The IDs,
week and stop below are illustrative. Copy the values from your observation.

## Before kickoff (`prematch`)

Include `week`, `formation`, `xi`, `bench`, `press`, `route`, `cover` and
`outlet`. Optionally include `sign` with one affordable market ID.

- Pick 11 available players, including one G. The formation gives the exact
  D, M and F counts in order. Choose `4-3-3`, `4-4-2` or `4-5-1`.
- Pick zero to nine other available players for the bench. Use each ID once.

```json
{"week":1,"formation":"4-4-2","xi":["G1","D1","D2","D3","D4","M1","M2","M3","M4","F1","F2"],"bench":["G2","M5"],"press":"balanced","route":"central","cover":"balanced","outlet":false}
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
{"stop":"01-CHE-FUL@60","subs":[["M2","M5"]],"route":"wide"}
```
