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

{{notebook}}

Include the current `turn` in every request, including notebook operations.
Use each new turn number once. A rejected action pauses the match.
Read `correction.previous_action` and `correction.error` and send the entire
revised action. The first legal choice advances play. Ten rejections at the
same decision end the episode incomplete. Stop when `done` is true.
