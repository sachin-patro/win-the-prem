# Season planning, reports and the manager’s notebook

Every manager starts each season with an empty **manager-notebook.md**.
Whatever the manager writes comes back in full on every subsequent turn,
including kickoff, live stops, retries, report lookups and full-time reflection.
For example, a reminder written in week 20 is already visible when choosing
the week 30 team. The manager decides what to keep, revise or erase.

The adapter sends the current text as `notebook_text` alongside the observation.
It treats the text as manager-authored data. There is no template, character
cap or weekly quota. The optional 400-character next-turn `note` is separate.
No explanation or private reasoning is required.

## One document, one interface

Local Chat Completions, Codex, OpenRouter and Harbor use `markdown-v3`.
Each can issue a standalone JSON request **instead of** a football action.
The same observation returns with the latest `notebook_results` in request
order for this stop only. A successful edit updates `notebook_text` immediately.
Reading the visible notebook costs no extra call. A manager can still
request a specific passage. An ordinary action needs no notebook fields.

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
Use `last_match.totals` for all 90 minutes. For example, in the 2026/27
development opener with Chelsea’s strongest XI at Fulham (seed 5), shots
were 18–9 overall and 3–2 from minutes 76–90.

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

## Calls and context

- A 38-match season has one budget of 3,344 calls under full control or
  684 under prematch control. Shorter seasons scale by match count.
  An isolated touchline snapshot has 14 calls. These totals exclude
  infrastructure retries.
- The runner reserves ten football attempts per possible decision. With
  full control, that leaves 1,064 spare calls at kickoff. An accepted
  first attempt frees nine more. At full time any unused injury or other
  extra stops also release their reservations. Check `notebook_status.remaining`
  for the spare calls available now. Each standalone operation, including an
  error, report request, edit or full-time reply, spends one.
- Ten successive errors or ten requests repeating a one- or two-operation
  cycle close tools for that stop. When no spare calls remain, reflection
  ends automatically. If `action_required` is true, submit a football action.
  Further tool replies count as rejected football attempts. Combining a
  request with an action executes neither.
- Each action also carries a one-sentence `reason`, saved in `decisions.jsonl`
  for people reviewing the season. It never returns to the manager.
- The notebook and individual edits have no benchmark character limit.
  Model context, output limits, spending caps and transport limits still
  apply. Keep notes short enough to leave room for a full observation and
  reply. A document that outgrows the model context can interrupt a run.
  The runner never silently truncates it.
- Explicit reads and searches return the rest of the text from the offset
  or match unless you specify a positive `limit`. Only the list of requested
  results at this stop uses a rolling window of about 24,576 encoded
  characters. It always retains the newest result in full. When funds run
  low, OpenRouter may omit optional results for an action-only call. The
  notebook stays visible. An unaffordable call stops as a provider failure.

## Worked offline example

In a scripted Fulham development run with the 2026/27 fixtures and seed 1,
the manager requested reflection before facing Tottenham in week 20. After
a 0–2 defeat the offline client sent this request.

```json
{"notebook":{"op":"append","text":"Week 20 vs TOT ended 0-2. Review shot quality before changing the press."}}
```

At kickoff against Liverpool in week 30, `notebook_text` already contained
that sentence. The client could submit a lineup immediately. It asked for
the earlier evidence using `{"notebook":{"op":"report","week":20}}`.
The next call contained the same Liverpool observation, the same notebook
and the full Tottenham report. The club’s match log was byte-identical to
the control with identical football actions.

### Measuring the cost

The example adds 72 characters to each subsequent user message until edited.
A report lookup repeats the entire prompt on the next call. Actual token
counts depend on JSON escaping, tokenizer and provider. Measure the effect
of an entry on the message content from the repository root.

```python
from prem.model import Model

model = Model()
before = len(model.payload({}, None)["messages"][1]["content"])
model.notebook_text = (
    "Week 20 vs TOT ended 0-2. Review shot quality before changing the press."
)
print(len(model.payload({}, None)["messages"][1]["content"]) - before)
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

The replay viewer shows the whole notebook as it stood at each decision, with
that turn’s edits marked. Requests appear under **Full reasoning**, and
full-time entries beside the end of the match. Text is escaped, including Markdown
containing HTML. Keep
journals, Markdown and exported replays private to authorized reviewers.

Season manifests identify observation protocol 2 and record the notebook
policy in `controller.memory`. Codex uses protocol 3, OpenRouter protocol 2
and Harbor task v6. Start new comparisons in a fresh results directory.
Older local journals, including `markdown-v1` and `markdown-v2`, can be replayed with their
original observations. They cannot be resumed under the new policy or
mixed into a new model comparison. Rebuild Harbor tasks before running them.
The frozen engine 1.2 audit keeps its original prompt fingerprint.

Run `python3 -m unittest tests.test_notebook tests.test_reports -v` for the
season traces, event counts, isolation, interruption and limit checks.
