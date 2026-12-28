"""Common controller for the live episode and its independent offline replay."""

from prem.decisions import InvalidReply
from prem.football import require
from prem.model import MAX_REASON
from prem.notebook import MAX_NOTE, POLICY, request
from prem.numbers import PLAYER_IDS


class Manager:
    def __init__(self, label, exchange):
        self.metadata = {
            "model": label,
            "protocol": "harbor-v7",
            "memory": POLICY.copy(),
            "player_ids": PLAYER_IDS,
        }
        self.exchange = exchange
        self.turn = 0
        self.notebook_text = ""
        self.notebook_results = []
        self.notebook_status = None
        self.note = ""
        self.reason = ""
        self.usage = dict(calls=0, tokens=0, cost=None)

    def __call__(self, obs, error):
        self.turn += 1
        packet = self.exchange(
            dict(
                turn=self.turn,
                notebook_text=self.notebook_text,
                notebook_status=self.notebook_status,
                observation=obs,
                correction=error,
                **(
                    dict(notebook_results=self.notebook_results)
                    if self.notebook_results
                    else {}
                ),
                done=False,
            )
        )
        require(packet.get("turn") == self.turn, "Stale turn")
        # Optional telemetry is diagnostic only. It never determines reward.
        for key in (
            "calls",
            "tokens",
            "prompt_tokens",
            "completion_tokens",
            "latency_ms",
            "corrections",
            "unconfirmed_calls",
        ):
            value = packet.get(key)
            if type(value) is int and value >= 0:
                self.usage[key] = value
        for key in ("cost", "reserved"):
            value = packet.get(key)
            if type(value) in (float, int) and 0 <= value < float("inf"):
                self.usage[key] = value
        if "notebook" in packet:
            return request(packet)
        self.note = str(packet.get("note", ""))[:MAX_NOTE]
        self.reason = str(packet.get("reason", ""))[:MAX_REASON]
        if packet.get("invalid"):
            raise InvalidReply(
                str(packet.get("error", "Return a valid action object"))[:400],
                packet.get("response"),
            )
        return packet.get("action")
