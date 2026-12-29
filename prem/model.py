"""Stateless Chat Completions transport with a season notebook."""

import json
import os
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .brief import REPLY, assignment, model_prompt, references, template
from .decisions import InvalidReply
from .football import require
from .notebook import DOCUMENT, MAX_NOTE, POLICY, request
from .numbers import PLAYER_IDS
from .runner import ProviderFailure, encode, scripted
from .trace import reply as reply_trace

MAX_REASON = 400  # characters kept, not a reason to reject an answer
TIMEOUT = 600  # seconds, long enough for models that reason before answering


def fake_client(body):
    state = json.loads(body["messages"][-1]["content"])
    response = encode(
        dict(
            action=scripted(state["observation"]),
            reason="Keeps the strongest rested team on the pitch.",
            note="Review fitness before kickoff.",
        )
    )
    return dict(
        choices=[dict(message=dict(content=response))],
        usage=dict(total_tokens=0, cost=0),
    )


class Model:
    reply = REPLY
    trace = None  # the runner sets this to keep each reply for review

    def __init__(self, model="offline", client=None, endpoint=None):
        self.client = client or (fake_client if model == "offline" else self.request)
        self.endpoint = endpoint or os.getenv(
            "PREM_BASE_URL", "http://127.0.0.1:8000/v1"
        )
        url = urlsplit(self.endpoint)
        require(
            url.scheme in ("http", "https")
            and url.hostname
            and not (url.username or url.password or url.query or url.fragment),
            "Invalid base URL",
        )
        self.metadata = dict(
            model=model,
            player_ids=PLAYER_IDS,
            prompt=model_prompt(template(), references(), self.reply),
            context="one observation + full notebook + last note + requested results at this stop + most recent rejection",
            memory=POLICY.copy(),
            max_note=MAX_NOTE,
            max_tokens=None,
            tools=[DOCUMENT],
            endpoint=self.endpoint if not client and model != "offline" else "offline",
        )
        self.prompt = model_prompt(
            "Manage the current match. Make one decision at this stop.",
            references(),
            self.reply,
        )
        self.reset()

    def reset(self):
        self.notebook_text = ""
        self.notebook_results = []
        self.notebook_status = None
        self.note = ""
        self.reason = ""
        self.usage = dict(calls=0, tokens=0, cost=None)

    def set_scenario(self, sc):
        self.reset()
        rules = references(sc.market)
        # The recorded template stays identical across clubs in a panel. The
        # manifest already records the club, roster and number of matches.
        self.metadata["prompt"] = model_prompt(template(sc.market), rules, self.reply)
        self.prompt = model_prompt(assignment(sc), rules, self.reply)

    def set_task(self, brief, rules):
        self.reset()
        self.prompt = model_prompt(brief, rules, self.reply)

    def request(self, body):
        headers = {"Content-Type": "application/json"}
        if key := os.getenv("PREM_API_KEY"):
            headers["Authorization"] = "Bearer " + key
        req = Request(
            self.endpoint.rstrip("/") + "/chat/completions",
            data=encode(body).encode(),
            headers=headers,
        )
        with urlopen(req, timeout=TIMEOUT) as response:
            return json.load(response)

    def restore(self, rows, result):
        if rows:
            self.note = rows[-1]["note"]
        previous = result or (rows[-1]["usage"] if rows else {})
        for k in self.usage:
            self.usage[k] = previous.get(k, self.usage[k])

    def payload(self, obs, error):
        state = dict(
            observation=obs,
            note=self.note,
            correction=error,
            notebook_text=self.notebook_text,
        )
        if self.notebook_status:
            state["notebook_status"] = self.notebook_status
        if self.notebook_results:
            state["notebook_results"] = self.notebook_results
        message = encode(state)
        return dict(
            model=self.metadata["model"],
            messages=[
                dict(
                    role="system",
                    content=self.prompt,
                ),
                dict(role="user", content=message),
            ],
        )

    def __call__(self, obs, error):
        body = self.payload(obs, error)
        self.usage["calls"] += 1
        try:
            data = self.client(body)
            usage = data.get("usage") or {}
            if self.usage["tokens"] is not None:
                self.usage["tokens"] = (
                    self.usage["tokens"] + usage["total_tokens"]
                    if "total_tokens" in usage
                    else None
                )
            if usage.get("cost") is not None:
                self.usage["cost"] = (self.usage["cost"] or 0) + float(usage["cost"])
            raw = data["choices"][0]["message"]["content"]
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
        ) as exc:
            raise ProviderFailure(type(exc).__name__) from exc
        self.keep(obs, data)
        return self.parse(raw)

    def keep(self, obs, data):
        if self.trace:
            self.trace(obs, **reply_trace(data))

    def parse(self, raw):
        self.reason = ""
        try:
            output = json.loads(raw)
            encode(output)
        except (TypeError, ValueError, RecursionError) as exc:
            raise InvalidReply(
                "Return a JSON action with optional note or a standalone notebook request",
                raw,
            ) from exc
        if isinstance(output, dict) and "notebook" in output:
            return request(output)
        if not isinstance(output, dict) or "action" not in output:
            raise InvalidReply(
                'Missing top-level "action". Put the full decision inside "action" with "note" alongside it.',
                raw,
            )
        note = output.get("note", "")
        if not isinstance(note, str):
            raise InvalidReply("Expected a string note", raw)
        self.note = note[:MAX_NOTE]
        reason = output.get("reason")
        self.reason = reason[:MAX_REASON] if isinstance(reason, str) else ""
        return output["action"]
