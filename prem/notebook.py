"""A single, private Markdown document. The operation journal is authoritative."""

import json
from dataclasses import dataclass

from .football import Invalid, require

MAX_NOTE = 400
MAX_OPS = 4
MAX_CHUNK = 2048
MAX_DOCUMENT = 32768
DOCUMENT = "manager-notebook.md"
JOURNAL = "notebook.jsonl"
POLICY = dict(
    version="markdown-v1",
    max_note_chars=MAX_NOTE,
    max_document_chars=MAX_DOCUMENT,
    max_chunk_chars=MAX_CHUNK,
    operations_per_decision=MAX_OPS,
    calls_per_reflection=MAX_OPS,
    context="requested results at current stop only",
)


@dataclass
class Request:
    operation: object


class NotebookLimit(RuntimeError):
    """The manager continued requesting tools after the last permitted result."""


def request(packet):
    # Never run a tool bundled with a football action.
    return Request(None if "action" in packet else packet["notebook"])


def execute(text, operation, reflection):
    require(
        isinstance(operation, dict), "Send one notebook operation without an action"
    )
    op = operation.get("op")
    if op in ("read", "search"):
        allowed = {"op", "offset", "limit"}
        offset = operation.get("offset", 0)
        limit = operation.get("limit", MAX_CHUNK)
        require(type(offset) is int and 0 <= offset <= len(text), "Invalid offset")
        require(
            type(limit) is int and 1 <= limit <= MAX_CHUNK, f"Use limit 1–{MAX_CHUNK}"
        )
        if op == "search":
            allowed.add("find")
            find = operation.get("find")
            require(
                isinstance(find, str) and 0 < len(find) <= MAX_CHUNK,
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
            isinstance(value, str) and len(value) <= MAX_CHUNK,
            f"Expected text up to {MAX_CHUNK} characters",
        )
        require(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), "Invalid Unicode")
        if op == "replace":
            find = operation.get("find")
            require(
                operation.keys() == {"op", "find", "text"}
                and isinstance(find, str)
                and 0 < len(find) <= MAX_CHUNK
                and text.count(find) == 1,
                "Use a unique, nonempty find string",
            )
            updated = text.replace(find, value, 1)
        else:
            require(operation.keys() == {"op", "text"}, "Use only op and text")
            updated = text + value if op == "append" else value
        require(
            len(updated) <= MAX_DOCUMENT, f"Notebook exceeds {MAX_DOCUMENT} characters"
        )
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


def full_time(week, opponent, last_match):
    # No next-week state, private match objects or new squad number assignments.
    return dict(
        phase="full_time",
        week=week,
        minute=90,
        opponent=opponent,
        fixture=last_match["fixture"],
        score=last_match["score"],
    )


class Notebook:
    def __init__(self, folder=None):
        self.folder = folder
        self.text = ""
        self.version = 0
        self.events = []
        self.reflections = set()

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
            updated, result = execute(self.text, operation, reflection)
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

    def results(self, where):
        return [
            e["result"]
            for e in self.events
            if e["decision"] == where["decision"] and e["phase"] == where["phase"]
        ]

    def consult(self, controller, where, view, correction):
        """Same transport and accounting on every call, outside football retries."""
        results = self.results(where)
        reflection = where["phase"] == "full_time"
        while True:
            if reflection and (
                len(results) == MAX_OPS or (results and results[-1].get("op") == "done")
            ):
                return
            controller.notebook_results = results.copy()
            note = controller.note
            try:
                answer = controller(view, correction)
            except Invalid:
                if not reflection:
                    raise
                answer = Request(None)
            finally:
                controller.notebook_results = []
                if reflection:
                    controller.note = note
            if not isinstance(answer, Request):
                if not reflection:
                    return answer
                answer = Request(None)
            if len(results) >= MAX_OPS:
                raise NotebookLimit("Notebook limit reached. Submit a football action.")
            event = self.record(where, answer.operation, controller.usage)
            results.append(event["result"])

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
            current = self.results(where)
            require(
                len(current) < MAX_OPS
                and not any(r.get("op") == "done" for r in current),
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
