"""A single, private Markdown document. The operation journal is authoritative."""

import json
from copy import deepcopy
from dataclasses import dataclass

from .decisions import MAX_ATTEMPTS, InvalidReply
from .football import Invalid, require

MAX_NOTE = 400
CONTEXT_CHARS = 24576
# A transfer window asks whether to enter, then allows up to three rounds.
WINDOW_STOPS = 4
DOCUMENT = "manager-notebook.md"
JOURNAL = "notebook.jsonl"

# Replay earlier journals with the limits and error receipts they recorded.
LEGACY_POLICY = dict(
    version="markdown-v1",
    max_note_chars=MAX_NOTE,
    max_document_chars=32768,
    max_chunk_chars=2048,
    operations_per_decision=4,
    calls_per_reflection=4,
    context="requested results at current stop only",
)
ON_DEMAND_POLICY = dict(
    version="markdown-v2",
    max_note_chars=MAX_NOTE,
    max_document_chars=32768,
    max_chunk_chars=2048,
    season_requests=1064,
    prematch_season_requests=304,
    snapshot_requests=4,
    loop_guard=10,
    context_chars=CONTEXT_CHARS,
    context="latest requested results at current stop only",
)


POLICY = dict(
    version="markdown-v3",
    max_note_chars=MAX_NOTE,
    season_calls=3344,
    prematch_season_calls=684,
    snapshot_calls=14,
    loop_guard=10,
    result_context_chars=CONTEXT_CHARS,
    context="full notebook every turn and latest requested results at this stop",
)


@dataclass
class Request:
    operation: object


def request(packet):
    # Never run a tool bundled with a football action.
    return Request(None if "action" in packet else packet["notebook"])


def execute(text, operation, reflection, *, policy=POLICY):
    chunk = policy.get("max_chunk_chars")
    require(
        isinstance(operation, dict), "Send one notebook operation without an action"
    )
    op = operation.get("op")
    if op in ("read", "search"):
        allowed = {"op", "offset", "limit"}
        offset = operation.get("offset", 0)
        limit = operation.get("limit", chunk or max(1, len(text)))
        require(type(offset) is int and 0 <= offset <= len(text), "Invalid offset")
        require(
            type(limit) is int and limit >= 1 and (chunk is None or limit <= chunk),
            f"Use limit 1–{chunk}" if chunk else "Use a positive integer limit",
        )
        if op == "search":
            allowed.add("find")
            find = operation.get("find")
            require(
                isinstance(find, str)
                and find
                and (chunk is None or len(find) <= chunk),
                "Expected a search string in find",
            )
            offset = text.find(find, offset)
        require(operation.keys() <= allowed, "Unsupported read or search field")
        return text, dict(
            op=op,
            offset=offset,
            text=text[offset : offset + limit] if offset >= 0 else "",
        )
    if op in ("write", "append", "replace"):
        value = operation.get("text")
        require(
            isinstance(value, str) and (chunk is None or len(value) <= chunk),
            f"Expected text up to {chunk} characters"
            if chunk
            else "Expected a text string",
        )
        require(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), "Invalid Unicode")
        if op == "replace":
            find = operation.get("find")
            require(
                operation.keys() == {"op", "find", "text"}
                and isinstance(find, str)
                and find
                and (chunk is None or len(find) <= chunk)
                and text.count(find) == 1,
                "Use a unique, nonempty find string",
            )
            updated = text.replace(find, value, 1)
        else:
            require(operation.keys() == {"op", "text"}, "Use only op and text")
            updated = text + value if op == "append" else value
        if cap := policy.get("max_document_chars"):
            require(len(updated) <= cap, f"Notebook exceeds {cap} characters")
        return updated, dict(op=op)
    if operation == {"op": "reflect"} and not reflection:
        return text, dict(op="reflect")
    if operation == {"op": "done"} and reflection:
        return text, dict(op="done")
    raise Invalid("Unsupported notebook operation at this stop")


def stamp(decision, week, obs):
    opponent = obs["opponent"]
    return dict(
        decision=decision,
        week=week,
        phase=obs["phase"],
        minute=obs.get("minute", 0),
        opponent=opponent if isinstance(opponent, str) else opponent["club"],
    )


def lookup(reports, where, operation):
    through = where["week"] - int(where["phase"] != "full_time")
    if operation.keys() == {"op", "week"} and type(operation["week"]) is int:
        week = operation["week"]
        if week <= through and week in reports:
            return reports[week]
    elif operation.keys() == {"op", "opponent"} and isinstance(
        operation["opponent"], str
    ):
        for week in reversed(reports):
            report = reports[week]
            if week <= through and report["opponent"] == operation["opponent"]:
                return report
    else:
        raise Invalid("Use report with one integer week or one opponent club code")
    raise Invalid("No completed match for that week or opponent this season")


def context(results):
    """Retain a bounded suffix, always including the latest complete result."""
    remaining = CONTEXT_CHARS
    kept = []
    for result in reversed(results):
        remaining -= len(json.dumps(result, separators=(",", ":"))) + 1
        if kept and remaining < 0:
            break
        kept.append(result)
    return deepcopy(kept[::-1])


class Notebook:
    def __init__(self, folder=None, scenario=None, *, policy=POLICY):
        self.policy = policy
        self.reports = {}
        self.weeks = scenario.weeks if scenario else 1
        self.stops = 1 if not scenario or scenario.control == "prematch" else 6
        if policy == ON_DEMAND_POLICY:
            key = "prematch_season_requests" if self.stops == 1 else "season_requests"
            self.budget = policy[key] * self.weeks // 38
        elif policy == POLICY:
            key = "prematch_season_calls" if self.stops == 1 else "season_calls"
            self.budget = (
                policy[key] * self.weeks // 38 if scenario else policy["snapshot_calls"]
            )
        # Each window decision gets the same calls as any other stop.
        self.windows = scenario.windows if scenario else ()
        if self.windows:
            self.budget += (
                len(self.windows)
                * WINDOW_STOPS
                * self.budget
                // self.weeks
                // self.stops
            )
        self.folder = folder
        self.text = ""
        self.version = 0
        self.events = []
        self.reflections = set()

    def remember(self, report, numbers):
        self.reports[report["week"]] = numbers.encode(report) if numbers else report

    def publish(self):
        path = self.folder / DOCUMENT
        temp = path.with_suffix(".tmp")
        temp.write_bytes(self.text.encode())
        temp.replace(path)

    def record(self, where, operation, usage, *, replay=False):
        reflection = where["phase"] == "full_time"
        try:
            require(
                self.folder is not None or operation != {"op": "reflect"},
                "No full-time turn in standalone snapshots",
            )
            if (
                self.policy != LEGACY_POLICY
                and isinstance(operation, dict)
                and operation.get("op") == "report"
            ):
                updated = self.text
                result = dict(
                    op="report", report=lookup(self.reports, where, operation)
                )
            else:
                updated, result = execute(
                    self.text, operation, reflection, policy=self.policy
                )
        except Invalid as exc:
            updated, result = self.text, dict(error=str(exc))
        if updated != self.text:
            self.version += 1
        if result.get("op") == "reflect":
            self.reflections.add(where["week"])
        result.update(version=self.version, length=len(updated))
        event = dict(
            id=len(self.events) + 1,
            **where,
            request=operation,
            result=result,
            usage=usage.copy(),
        )
        if self.folder and not replay:
            with (self.folder / JOURNAL).open("a") as journal:
                print(
                    json.dumps(event, separators=(",", ":"), allow_nan=False),
                    file=journal,
                )
        changed = self.text != updated
        self.text = updated
        self.events.append(event)
        if changed and self.folder and not replay:
            self.publish()
        return event

    def current(self, where):
        # A resume at kickoff can already have requests after the previous
        # reflection. Its "done" still closes that reflection.
        return [
            event
            for event in self.events
            if event["decision"] == where["decision"]
            and event["phase"] == where["phase"]
        ]

    def available(self, where, rows):
        # Only count committed football attempts before this stop. During
        # replay the journal may already contain the rest of the season.
        reflection = where["phase"] == "full_time"
        completed = rows[: where["decision"] - int(not reflection)]
        spent = len(self.events) + sum(row["attempts"] for row in completed)
        future = (self.weeks - where["week"]) * self.stops
        future += WINDOW_STOPS * sum(w > where["week"] for w in self.windows)
        if not reflection:
            # Reserve all attempts here, including any rejections so far.
            this_week = [row for row in completed if row["week"] == where["week"]]
            trades = sum(row["observation"]["phase"] == "window" for row in this_week)
            future += self.stops - (len(this_week) - trades)
            if where["phase"] == "window":
                future += WINDOW_STOPS - trades
        return self.budget - spent - future * MAX_ATTEMPTS

    def status(self, events, where, rows):
        if self.policy == LEGACY_POLICY:
            return dict(remaining=self.policy["operations_per_decision"] - len(events))
        remaining = (
            self.budget - len(self.events)
            if self.policy == ON_DEMAND_POLICY
            else self.available(where, rows)
        )
        if remaining <= 0:
            return dict(remaining=0, reason="Remaining calls reserved for football")
        span = self.policy["loop_guard"]
        if len(events) >= span:
            recent = events[-span:]
            requests = [event["request"] for event in recent]
            if (
                all("error" in event["result"] for event in recent)
                or requests[:-2] == requests[2:]
            ):
                return dict(
                    remaining=0,
                    reason="Repeated notebook requests or errors at this stop",
                )
        return dict(remaining=remaining)

    def consult(self, controller, where, view, correction, *, rows=()):
        """Only a reply to an explicit action-only prompt can use a football retry."""
        events = self.current(where)
        reflection = where["phase"] == "full_time"
        while True:
            status = self.status(events, where, rows)
            if reflection and (
                not status["remaining"]
                or (events and events[-1]["result"].get("op") == "done")
            ):
                return
            if not status["remaining"]:
                status["action_required"] = True
            controller.notebook_text = self.text
            controller.notebook_status = status
            controller.notebook_results = context([event["result"] for event in events])
            note = controller.note
            try:
                answer = controller(deepcopy(view), deepcopy(correction))
            except Invalid:
                if not reflection:
                    raise
                answer = Request(None)
            finally:
                controller.notebook_results = []
                controller.notebook_text = ""
                controller.notebook_status = None
                if reflection:
                    controller.note = note
            if not isinstance(answer, Request):
                if not reflection:
                    return answer
                answer = Request(None)
            if not status["remaining"]:
                raise InvalidReply(
                    "Notebook unavailable. Submit the football action now.", None
                )
            events.append(self.record(where, answer.operation, controller.usage))

    def restore(self, events, rows, week, obs, *, verify):
        previous = (0, False)
        for event in events:
            index = event["decision"]
            reflection = event["phase"] == "full_time"
            require(
                type(index) is int
                and 1 <= index <= len(rows) + int(not reflection)
                and (index, reflection) >= previous,
                "Reordered notebook operation",
            )
            previous = index, reflection
            row = (
                rows[index - 1]
                if index <= len(rows)
                else dict(week=week, observation=obs)
            )
            view = row["observation"]
            require(view["phase"] != "complete", "Notebook after season")
            where = stamp(index, row["week"], view)
            if reflection:
                next_week = rows[index]["week"] if index < len(rows) else week
                require(
                    next_week == row["week"] + 1 and row["week"] in self.reflections,
                    "Unexpected reflection",
                )
                where.update(phase="full_time", minute=90)
            else:
                require(row.get("source") != "adaptive", "Notebook at delegated stop")
            current = self.current(where)
            require(
                self.status(current, where, rows)["remaining"] > 0
                and not any(e["result"].get("op") == "done" for e in current),
                "Excess notebook operation",
            )
            require(
                self.record(where, event["request"], event["usage"], replay=True)
                == event,
                "Divergent notebook operation",
            )
        if verify:
            require(
                (self.folder / DOCUMENT).read_bytes() == self.text.encode(),
                "Divergent notebook document",
            )
        else:
            self.publish()
