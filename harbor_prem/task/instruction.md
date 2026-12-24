{{assignment}}

## Using the workspace

Read `RULES.md` for competition rules, `ACTIONS.md` for valid decisions and
`GLOSSARY.md` for the squad and match statistics.

Run `python play.py` to see your current turn. Submit the turn number and
your action together. For example, to keep the current plan at a touchline
stop, replace the sample turn and stop with the values you received.

```sh
python play.py '{"turn":2,"action":{"stop":"01-CHE-FUL@45","hold":true}}'
```

Use the returned turn number for each subsequent submission, including a
correction. Continue until the response is `{"done":true}`.
