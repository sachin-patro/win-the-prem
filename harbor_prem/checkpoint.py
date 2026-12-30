"""Host-only write-ahead journal. Never put this file in a task or a prompt."""

import json
import os
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from prem.football import Invalid, require
from prem.runner import encode, read


@contextmanager
def exclusive(path):
    # Separate launcher and agent locks. A Harbor child can outlive its launcher.
    with path.open("a") as file:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            raise Invalid("Harbor run already active in this directory") from None
        yield


def digest(data):
    return sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def save_checkpoint(root, state):
    # Publish whole turns atomically, including the packet awaiting POST.
    path = root / "checkpoint.json"
    temp = path.with_suffix(".tmp")
    with temp.open("w") as file:
        file.write(encode(dict(state=state, checksum=digest(state))))
        file.flush()
        os.fsync(file.fileno())
    temp.replace(path)


def load_checkpoint(root):
    data = read(root / "checkpoint.json")
    state = data["state"]
    require(data["checksum"] == digest(state), "Damaged Harbor checkpoint")
    return state


@contextmanager
def agent_session():
    config = os.environ.get("PREM_HARBOR_SESSION")
    if not config:  # A standalone task launched directly with Harbor.
        yield None
        return
    root, index, job = json.loads(config)
    root = Path(root)
    with exclusive(root / "agent.lock"):
        state = load_checkpoint(root)
        trial = state["trials"][index]
        require(trial["job"] == job and not trial["verified"], "Stale Harbor job")
        yield Journal(root, state, trial)


class Journal:
    def __init__(self, root, state, trial):
        self.root = root
        self.state = state
        self.trial = trial
        self.turns = trial["turns"]
        self.index = 0

    def replay(self, view, manager):
        if self.index == len(self.turns):
            return None
        item = self.turns[self.index]
        packet = item["packet"]
        require(
            not view["done"]
            and view["turn"] == packet["turn"] == self.index + 1
            and digest(view) == item["view"],
            "Divergent Harbor checkpoint replay",
        )
        self.index += 1
        manager.note = packet["note"]
        manager.reason = packet["reason"]
        if hasattr(manager, "budget"):
            # The ledger may include later calls that never returned a packet.
            manager.week = view["observation"].get("week", manager.week)
        else:
            manager.usage.update({k: packet[k] for k in manager.usage})
        return packet

    def record(self, view, packet):
        require(packet["turn"] == len(self.turns) + 1, "Unexpected Harbor turn")
        self.turns.append(dict(view=digest(view), packet=packet))
        self.index += 1
        save_checkpoint(self.root, self.state)

    def failed(self, reason):
        self.trial["failure"] = reason
        save_checkpoint(self.root, self.state)
