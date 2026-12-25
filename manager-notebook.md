# Manager’s notebook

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

Local Chat Completions, Codex, OpenRouter and Harbor use `markdown-v1`.
Each can issue a standalone JSON request **instead of** a football action.
The same observation returns with `notebook_results` in request order for
this stop only. The manager can inspect the results and issue another request
or submit its action. An ordinary action needs no notebook fields.

| Request inside `notebook` | Effect |
| --- | --- |
| `{"op":"read","offset":100,"limit":500}` | Return up to 500 characters starting at character 100. Offsets start at zero. |
| `{"op":"search","find":"Week 20","limit":300}` | Find the first exact match from the optional offset. Return text starting there, or offset −1 and empty text on a miss. |
| `{"op":"append","text":"\n## Run-in\nRotate after short rest."}` | Append the supplied text verbatim. |
| `{"op":"replace","find":"Rotate after short rest.","text":"Check fitness first."}` | Edit any earlier passage by matching a unique nonempty string. Use empty replacement text to delete it. |
| `{"op":"write","text":"# New plan\n"}` | Replace the entire document. An empty string clears it. |
| `{"op":"reflect"}` | Request a full-time opportunity for this match. Multiple requests still schedule just one session. |
| `{"op":"done"}` | Finish a full-time session early. |

The runner fixes the filename. No paths, other files, shell, web access,
seeds or private simulator state are available through this interface. Even
file-capable managers use the same scoped operations for comparable accounting.
Harbor includes its current `turn` alongside `notebook`. Its verifier rebuilds
the files independently. A new manager or season starts empty.

### Optional full-time reflection

Request `reflect` at any assigned stop. After the whistle the runner supplies
only the completed fixture, week, opponent, minute 90 and manager-relative
score in a `full_time` observation. The manager can inspect or revise its
document, including after match 38. Football actions cannot change a finished
match. No request means no additional full-time call. Standalone touchline
snapshots have separate, temporary notebooks and many possible continuations,
so they have no single result to reflect on.

## Limits and accounting

- Each assigned decision allows four notebook operations in total, shared
  across retries, plus the existing ten football attempts. A notebook request
  never uses a football attempt or advances time. Invalid operations return
  an error and count against the tool allowance. Combining a notebook request
  with an action executes neither. A fifth request ends the run incomplete
  with `notebook_limit`. Each requested reflection ends at `done` or four calls.
- The document holds 32,768 Unicode code points. Each `text` or `find` accepts
  up to 2,048. A read defaults to 2,048 characters, with a smaller `limit`
  available. Four reads return at most 8,192 characters plus metadata. Writes
  return a receipt with version and length. No document contents are sent
  automatically on a new decision, even when the notebook is full.
- Each request uses the usual model transport. Every extra call contributes
  to usage, including tokens and cost where reported. OpenRouter reserves each
  call against the same experiment budget. Existing output limits still apply,
  so a model may need smaller writes. A decision can use up to 14 calls before
  infrastructure failures, plus a separate four per requested reflection.
  The full-season ceiling is 3,344 calls for 228 decisions and 38 reflections,
  excluding infrastructure retries. Providers without a monetary cap can still
  incur substantial charges within these limits.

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

Compared with the original short-note contract, the common instructions add
1,283 characters per call. The initial user message adds **zero** characters
regardless of notebook size. In the trace, the receipt adds 61 characters to
the follow-up user message and the search result adds 161. Each request also
costs an extra call that repeats the observation and instructions. Results
remain in context through retries at that stop. JSON escaping, tokenizer,
provider wrappers and the Codex schema affect actual token usage.

Reproduce these message-content counts offline from the repository root.

```python
from prem.brief import REPLY, SHORT_REPLY
from prem.model import Model
from prem.notebook import Notebook
from prem.runner import encode

m = Model()
book = Notebook()
before = encode(dict(observation={}, note="", correction=None))
instructions = len(REPLY) - len(SHORT_REPLY)
text = (
    "## Week 20 vs Chelsea\nUp 2-0. Keep an outlet. Revisit in week 30.\nRoute: central"
)
for op in [
    None,
    dict(op="append", text=text),
    dict(op="search", find="Week 20", limit=100),
]:
    if op:
        m.notebook_results = [book.record(dict(phase="prematch"), op, {})["result"]]
    extra = len(m.payload({}, None)["messages"][1]["content"]) - len(before)
    print(extra, instructions + extra)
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

The manifest’s `controller.memory` records the policy and limits. Comparisons
check the policy before pooling runs or resuming an existing report. Use a
fresh results directory for this version. Older runs and saved reports remain
replayable. The frozen engine 1.2 audit keeps its original prompt fingerprint.
The scripted reference, transfers, match rules and scoring are unchanged.

Run `python3 -m unittest tests.test_notebook -v` for the season trace, revision
history, interruption, reflection and limit checks.
