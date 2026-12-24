# Reading the match

- G, D, M and F mean goalkeeper, defender, midfielder and forward.
- Higher `rating` means greater overall ability. `grade` is the scouting
  estimate for a signing. `form` reflects recent results.
- Higher `fit` means fresher. `short_rest` means reduced recovery before
  the next match. Positive `out` means weeks unavailable.
- `press` sets pressure on opponents (`low`, `balanced`, `high`).
  `route` directs attacks through the middle, wings or direct play
  (`central`, `wide`, `direct`). `cover` prioritizes a defensive area
  (`left`, `center`, `right`, `balanced`). `outlet` is a boolean.
  Set it to true to keep a player forward for counterattacks.
- In live `score` and `counts`, your team comes first. In events, team 0
  is home and team 1 is away. Routes use the attacker’s perspective.
  Box entries use the defender’s perspective. `xg` means expected goals.
- At a stop, `subs` and `windows` count substitutions and windows remaining.
