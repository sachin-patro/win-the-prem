# Protect the Lead — full game spec

Build a playable, single-player soccer tactics game for the browser. The player coaches from the touchline, changes tactics as the match unfolds, and sees the consequences in an animated pitch and match feed. One match should take about four to eight minutes at normal speed. The game opens directly to a menu with three playable modes.

## Game modes

| Mode | Starting point | Finish |
| --- | --- | --- |
| **Quick Match** | Pick two fictional clubs and kick off at 0–0 with eleven players each. | Play 90 minutes and show the result, match stats, and decisive events. |
| **Touchline Cup** | Pick one of four clubs in a single round-robin competition. | Coach all three fixtures, then show the final table and crown the winner or joint winners. |
| **Protect the Lead** | Take over at minute 75, up 1–0 with ten players and one substitution left. | Play through minute 90 and classify the final score as a win, draw, or loss. |

Give the four clubs distinct colors, strengths, and AI tendencies. For instance, one team creates chances from wide overloads, one presses high, one attacks through the middle, and one counters quickly. Use original names and a shared set of game rules. Quick Match should allow an instant rematch. The challenge should support retrying the same scenario or drawing a new one. Cup ties are broken by points, goal difference, then goals scored, with shared placing if clubs remain tied. Show those rules on the table. Award one Cup result per fixture and simulate the remaining AI fixture in each round with the same match engine.

## What the player does

1. **Read the match.** Keep the clock, score, cards, stamina, and remaining substitutions visible. Show recent attacks and short tactical clues, such as “Their right winger has beaten our defender twice.” Pitch highlights and the feed should describe the same events.
2. **Change the plan.** Pick a defensive shape (**Low block**, **Balanced**, or **High press**) and a route to goal (**Through the middle**, **Use the wings**, or **Direct to the striker**). Show the active plan and any changes queued for the next simulation window. Give each choice a brief explanation of its trade-off.
3. **Make substitutions.** Choose a tired player and a bench player from a small roster with positions and stamina. Apply each valid swap once, refresh the relevant position’s stamina, and reflect the change in the lineup and feed. Full matches use three substitutions under this competition’s rules. The challenge starts with one left.
4. **Manage the clock.** Provide pause, normal speed, fast-forward, and a continue button at halftime. Allow tactical planning while paused. Keep the player in control at full time and require a clear action to advance the Cup.

A typical decision should have context. At 82 minutes, the opponent has pushed both fullbacks high and our winger is tiring. A low block may protect the box but give up repeated crosses. A fresh defender can improve that flank, and a direct outlet can punish the space behind their fullbacks. Let the player see which part of the plan took effect in the next few possessions.

## Match simulation

Build a seeded simulation module independent of rendering and browser timers. Advance game time in short windows and resolve multiple possessions per window. Determine the attacking team, approach, chance quality, and result from club attributes, tactics, player fitness, player count, and the current score. Derive shots, shots on target, possession, goals, cards, and feed entries from actual simulated events. Include a small number of recognizable events such as interceptions, breaks, crosses, saves, and goals. Use those events to drive the pitch animation.

Give each tactic a measurable cost. A high press wins some balls earlier but drains stamina and leaves space when beaten. A low block protects the center but concedes territory. Wing play stretches narrow opponents and depends on fresh wide players. Direct play can bypass a press and concedes more possessions when the striker is isolated. Have the AI react to game state, such as chasing a goal late or protecting a lead, while preserving each club’s tendencies. Keep balance values in one configuration that Astra can tune from headless match results.

Separate simulation randomness from animation and UI timers. The same seed and sequence of applied decisions must reproduce the same event log and result at any speed. Switch tactics at documented boundaries, count substitutions and goals exactly once, stop the clock at full time, and make Tab switching or refreshing safe. Use a seeded default scenario for the first challenge so the initial experience is reproducible.

## Interface and delivery

- Build a responsive **touchline dashboard**. On desktop, put the pitch and scoreboard at the center, the match feed beside the pitch, and the player’s controls within reach. On mobile, prioritize the visible score, pitch, and tactics, with the feed and stats below. Use real button states, readable contrast, keyboard navigation, and a reduced-motion treatment for pitch animation.
- Show halftime and full-time summaries with a clear scoreline, substitutions, key events, and comparative stats. The Cup view shows played fixtures, the next opponent, and standings. The challenge result shows whether the lead held and offers a rematch.
- Save the current match and Cup progress in the browser, including the seed, simulation state, and decisions. Resume from the last committed simulation window. Offer **Continue** and **New Game** from the menu, and confirm before overwriting an active save.
- Deliver the playable game, a README with exact run and test commands, and the tests. Use local game logic and built-in opponent AI so Astra can run it in a browser from a fresh checkout. Pick the simplest maintainable browser stack that supports the game and whatever tests it needs.

## Acceptance checks

- Complete a Quick Match from kickoff to full time. Change tactics while paused, resume, make a legal substitution, and verify that the feed, scoreboard, and final stats agree.
- Complete all three player fixtures of the Cup. Verify AI scores, points, goal differences, tie handling, and the final standings independently from the standings view.
- Start Protect the Lead at 75 minutes, 1–0, ten players, one remaining substitution. Find reproducible seeds for a win, draw, and loss so each result screen can be checked.
- Refresh mid-match and resume. Finish with the same seed and recorded decisions at two playback speeds and confirm identical results and event logs.
- Run headless batches with the same seeds across tactics. Check that the tactics have the intended trade-offs and that the same fixed plan does not dominate every club or match state. Record any balance adjustments in the README.
- Play the menu, match controls, and result screens on desktop and a narrow mobile viewport. Check keyboard focus, pause/resume, and the ability to reach all controls without clipping.
