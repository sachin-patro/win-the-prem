"""Stateless Chat Completions transport with a bounded, manager-authored note."""

import json
import os
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .football import Invalid, require
from .runner import ProviderFailure, encode, scripted

PROMPT = """Manage your simulated football club to maximize league points. Return exactly one JSON
object {"action":{...},"note":"optional memory for next turn, up to 400 characters"}.
Use only the supplied observation. No tools. In prematch submit week (integer), xi (11 IDs),
bench (0-9 other IDs), formation (4-3-3,4-4-2,4-5-1), press (low,balanced,high),
route (central,wide,direct), cover (left,center,right,balanced), outlet (boolean).
Select one G and exactly the D,M,F counts in formation order. Out means weeks unavailable.
Fit and rating are higher when better. Optionally sign one market ID via sign within budget
and you may use it immediately. Short_rest means limited recovery before the next game.
At touchline copy observation.stop verbatim as the string value of action.stop. Pair it
with hold:true alone or with tactical keys, formation or
subs:[[outgoingID,incomingID],...]. Forced injuries can be replaced now. A red leaves
a vacancy. Do not exceed formation counts, remaining subs or windows. One window per
stop except minute 45 is free. Score and counts are us first. Team 0 is home.
Entries use defending side's perspective. Timeline routes use attacking side's perspective."""


def fake_client(body):
    state = json.loads(body["messages"][-1]["content"])
    response = encode(
        dict(
            action=scripted(state["observation"]), note="Review fitness before kickoff."
        )
    )
    return dict(
        choices=[dict(message=dict(content=response))],
        usage=dict(total_tokens=0, cost=0),
    )


class Model:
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
            prompt=PROMPT,
            context="one observation + last note",
            max_note=400,
            max_tokens=800,
            tools=0,
            endpoint=self.endpoint if not client and model != "offline" else "offline",
        )
        self.note = ""
        self.usage = dict(calls=0, tokens=0, cost=None)

    def request(self, body):
        headers = {"Content-Type": "application/json"}
        if key := os.getenv("PREM_API_KEY"):
            headers["Authorization"] = "Bearer " + key
        req = Request(
            self.endpoint.rstrip("/") + "/chat/completions",
            data=encode(body).encode(),
            headers=headers,
        )
        with urlopen(req, timeout=60) as response:
            return json.load(response)

    def restore(self, rows, result):
        if rows:
            self.note = rows[-1]["note"]
        previous = result or (rows[-1]["usage"] if rows else {})
        for k in self.usage:
            self.usage[k] = previous.get(k, self.usage[k])

    def __call__(self, obs, error):
        message = encode(dict(observation=obs, note=self.note, correction=error))
        body = dict(
            model=self.metadata["model"],
            max_tokens=self.metadata["max_tokens"],
            messages=[
                dict(role="system", content=self.metadata["prompt"]),
                dict(role="user", content=message),
            ],
        )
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
        try:
            output = json.loads(raw)
            encode(output)
        except (TypeError, ValueError, RecursionError) as exc:
            raise Invalid(
                "Return a valid JSON object containing action and optional note"
            ) from exc
        require(isinstance(output, dict) and "action" in output, "Missing action")
        note = output.get("note", "")
        require(type(note) is str, "Expected a string note")
        self.note = note[:400]
        return output["action"]
