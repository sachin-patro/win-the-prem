Manage the selected club to maximize league points. Win three points for a win
and one for a draw. A full season is compared with an adaptive manager using
the same schedule. A two-week smoke test checks completion only.

Run `python play.py` to see the current turn. Run
`python play.py '{"turn":1,"action":{...}}'` with that turn number and
your action. Each submission returns the next turn, a correction request,
or `{"done":true}`. There is one correction before a scripted fallback.

Before kickoff submit week, formation (4-4-2, 4-3-3 or 4-5-1), xi (11
available IDs matching the formation including one goalkeeper), bench
(up to nine other available IDs), press (low/balanced/high), route
(central/wide/direct), cover (left/center/right/balanced), and outlet
(boolean). You may include sign with an affordable market ID.

During play submit the exact stop and either hold set to true or your
changes to formation, press, route, cover, outlet, or subs. Each substitution
is a pair of outgoing and incoming IDs. Respect the substitution and window
limits. Your team is first in the score. Finish every match.
