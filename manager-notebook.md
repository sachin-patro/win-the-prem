# Season planning, reports and the manager’s notebook

A manager can record an observation during week 20, look it up in week 30 and
revise the original entry. The manager chooses the structure, timing and
content of a private **manager-notebook.md** for that season. No page template,
weekly reset or automatic summary applies. Every decision starts without any
notebook text. The existing 400-character next-turn `note` stays separate.

The manager may volunteer an observation, a brief reason, a prediction or a
reminder. The record can be wrong or incomplete. Never require an explanation
or request private reasoning. Reviewers can compare what the manager actually
consulted or wrote with subsequent events.

## One document, one interface

Local Chat Completions, Codex, OpenRouter and Harbor use `markdown-v2`.
Each can issue a standalone JSON request **instead of** a football action.
The same observation returns with the latest `notebook_results` in request
order for this stop only. The manager can inspect the results and issue another request
or submit its action. An ordinary action needs no notebook fields.

| Request inside `notebook` | Effect |
| --- | --- |
| `{"op":"read","offset":100,"limit":500}` | Return up to 500 characters starting at character 100. Offsets start at zero. |
| `{"op":"search","find":"Week 20","limit":300}` | Find the first exact match from the optional offset. Return text starting there, or offset −1 and empty text on a miss. |
| `{"op":"append","text":"\n## Run-in\nRotate after short rest."}` | Append the supplied text verbatim. |
| `{"op":"replace","find":"Rotate after short rest.","text":"Check fitness first."}` | Edit any earlier passage by matching a unique nonempty string. Use empty replacement text to delete it. |
| `{"op":"write","text":"# New plan\n"}` | Replace the entire document. An empty string clears it. |
| `{"op":"report","week":20}` | Retrieve your completed match from week 20. |
| `{"op":"report","opponent":"CHE"}` | Retrieve the latest completed match against CHE. |
| `{"op":"reflect"}` | Request a full-time opportunity for this match. Multiple requests still schedule just one session. |
| `{"op":"done"}` | Finish a full-time session early. |

The runner fixes the filename. No paths, other files, shell, web access,
seeds or private simulator state are available through this interface. Even
file-capable managers use the same scoped operations for comparable accounting.
Harbor includes its current `turn` alongside `notebook`. Its verifier rebuilds
the files independently. A new manager or season starts empty.

## Before kickoff

`remaining_fixtures` begins with the current week and ends with the last
scheduled match of this season. Each entry lists the week, opponent code,
whether you play at home and whether you had short rest **before** this
fixture. The separate `short_rest` flag concerns recovery **after** this
match. For example, in the congested calendar week 30 has normal rest
going in and reduced recovery into week 31.

Prematch `recent` lists up to five past results in home, away, home goals,
away goals order. During play, `recent` shows interval stats instead.
`last_match.recent` is the last interval, with inclusive `recent_minutes`.
Use `last_match.totals` for all 90 minutes. For example, in the development
Fulham opener with the strongest XI, shots at Chelsea were 5–21 overall
and 2–4 from minutes 76–90.

## Reviewing a completed match

Request `reflect` at any assigned stop for a `full_time` observation after
this match, including week 38. You can read or edit notes, request other
reports and finish with `done`. No request means no additional full-time
call. Standalone touchline snapshots have no season history or reflection.

All completed matches for your club are available even if you skipped
reflection. At week 30 send `{"notebook":{"op":"report","week":20}}`.
Read the last result’s `report`. For the return leg against Chelsea, use
`{"notebook":{"op":"report","opponent":"CHE"}}` before kickoff. Choose
exactly one selector. Current and future fixtures are unavailable until
full time. The report has the same fields as a reflection.

- `score` puts your club first. `totals.us` and `totals.them` count goals,
  shots, expected goals (`xg`), possessions, turnovers, own-third losses,
  box entries by defensive lane and counters over 90 minutes.
- `events` lists all shots with outcomes, cards, injuries, knocks, fatigue
  warnings, changes and emergency interventions. Team 0 is home and 1 away.
  Opponent changes show public tactics and substitution counts. Opponent
  identities, lineups and injury durations are omitted from reports.
- `starting` shows your XI, opening plan and assigned slots. Changes show
  the resulting plan and substitutions as outgoing and incoming numbers.
  `players` lists everyone who played for you, with squad number, minutes,
  shots, goals, xG and yellow and red events. A second booking appears as
  a red event with `second=true`. No assists or pass totals are inferred.

## Limits and accounting

- A 38-match season pools 1,064 optional requests (304 for prematch-only
  control). Shorter seasons scale the pool by match count. You can spend
  it at any time. Standalone touchline snapshots have four requests each.
  Reads, edits, report lookups, errors, `reflect` and every
  full-time reply including `done` each use one. Each football decision
  retains ten submission attempts. The full-control ceiling is 3,344 calls
  including up to 228 decisions, excluding infrastructure retries.
- Check `notebook_status.remaining`. Ten successive errors or ten requests
  repeating a one- or two-operation cycle close tools for that stop. An
  exhausted pool closes tools for the season. Reflection then ends automatically.
  At an active decision, `action_required` signals that you must submit a
  football action. Further tool replies count as rejected football attempts.
  A combined request and action executes neither.
- The document holds 32,768 Unicode code points. Each `text` or `find` accepts
  up to 2,048. A read defaults to 2,048 characters. Writes return a version
  and length. The latest results at the same stop share about 24,576 encoded
  characters. The newest result always fits in full. Earlier results may drop
  out of context and can be requested again.
- Each call uses the usual transport and counts toward usage. OpenRouter
  reserves against the shared experiment budget. When two current prompts
  would exceed the remaining funds, it requests a football action and can
  omit tool results to fit that call. An unaffordable call still stops the
  run as a provider failure. A call allowance cannot guarantee sufficient
  funds, provider capacity or time to finish the season.

## Worked offline trace

The development fixture in `tests/test_notebook.py` uses simulated Fulham,
seed 1. An offline client supplies the text. At 60′ against Chelsea in week 20,
Fulham lead 2–0. The client sends

```json
{"notebook":{"op":"append","text":"## Week 20 vs Chelsea\nUp 2-0. Keep an outlet. Revisit in week 30.\nRoute: central"}}
```

The match remains at 60′. After receiving a version 1 receipt the client lowers
the press and keeps an outlet. The 75′ observation still shows 2–0. The eventual
2–2 finish is unknown at that stop. The test interrupts play before the next
kickoff and resumes from disk.

Week 30 against West Ham opens without the text or any `notebook_results`.
The client asks

```json
{"notebook":{"op":"search","find":"Week 20","limit":100}}
```

The same kickoff observation returns with the matching passage at offset 3.
The client reads the route from the returned text and submits its lineup with
`"route":"central"`. A control run with identical football actions and no
notebook requests produces byte-identical match logs. This tests replay and
isolation. It gives no evidence that notebooks improve scores.

### Measured prompt cost

For the opening 2026/27 Fulham observation in the standard development
season, the 38 fixtures add 2,579 JSON characters. The initial request
counter adds 37. Notebook contents add zero until requested. The common
reply instructions add 2,605 characters over the short-note contract.
Each request repeats the observation and instructions. Token counts depend
on the provider, tokenizer, schema and JSON escaping.

Reproduce these message-content counts offline from the repository root.

```python
from prem.brief import REPLY, SHORT_REPLY
from prem.league import League, Scenario
from prem.model import Model
from prem.numbers import SquadNumbers
from prem.runner import encode

view = SquadNumbers().observe(League(Scenario(roster="2026-27")).observe())
before = len(encode(view))
del view["remaining_fixtures"]
print(before - len(encode(view)))
model = Model()
before = len(model.payload({}, None)["messages"][1]["content"])
model.notebook_status = dict(remaining=1064)
print(len(model.payload({}, None)["messages"][1]["content"]) - before)
print(len(REPLY) - len(SHORT_REPLY))
```

## History, replay and comparisons

Each legal standalone operation commits independently. A later illegal football
action or interruption cannot roll back a saved write. A rejected combined
request cannot write anything. Each newline in `notebook.jsonl` records an
operation, its result, usage, document version, decision number, week, opponent
and minute. Content changes increment the version. The Markdown file is an
atomic copy of the latest text. Resume rebuilds it from the journal, discards
a torn tail and restores the current stop’s results and remaining allowance.
Direct edits to the exported file are outside this protocol.

In the reviewer’s **Decisions** panel, expand a request to inspect its input
and result. Text is escaped, including Markdown containing HTML. The play that
followed appears separately. Full-time entries appear at minute 90. Keep
journals, Markdown and exported replays private to authorized reviewers.

Season manifests identify observation protocol 2 and record the notebook
policy in `controller.memory`. Codex uses protocol 3, OpenRouter protocol 2
and Harbor task v5. Start new comparisons in a fresh results directory.
Older local journals, including `markdown-v1`, can be replayed with their
original observations. They cannot be resumed under the new policy or
mixed into a new model comparison. Rebuild Harbor tasks before running them.
The frozen engine 1.2 audit keeps its original prompt fingerprint.

Run `python3 -m unittest tests.test_notebook tests.test_reports -v` for the
season traces, event counts, isolation, interruption and limit checks.
