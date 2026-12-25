"""Short player references for managers. Simulation and replay keep canonical IDs."""

from .football import require

PLAYER_IDS = "squad-numbers-v1"


class SquadNumbers:
    """Assign once in public roster order, including offers and later call-ups."""

    def __init__(self):
        self.numbers = {}
        self.players = {}
        self.opponents = {}

    def observe(self, obs):
        for key in ("squad", "market", "xi", "bench", "forced"):
            for player in obs.get(key, []):
                pid = player["id"]
                if pid not in self.numbers:
                    number = str(len(self.numbers) + 1)
                    self.numbers[pid] = number
                    self.players[number] = pid

        return self.encode(obs)

    def encode(self, data):

        # Event feeds also contain the other club's players. Keep these in a
        # separate namespace so they can never be submitted in our lineup.
        def number(pid):
            if pid in self.numbers:
                return self.numbers[pid]
            if pid not in self.opponents:
                self.opponents[pid] = f"opp{len(self.opponents) + 1}"
            return self.opponents[pid]

        def replace(value, field=None):
            if field == "slots" and isinstance(value, dict):
                return {slot: number(i) for slot, i in value.items()}
            if isinstance(value, dict):
                return {k: replace(v, k) for k, v in value.items()}
            if isinstance(value, list):
                return [replace(item, field) for item in value]
            if isinstance(value, str) and field in (
                "id",
                "player",
                "injury",
                "callup",
                "xi",
                "bench",
                "sign",
                "subs",
                "vacant",
            ):
                return number(value)
            return value

        return replace(data)

    def decode(self, action):
        if not isinstance(action, dict):
            return action

        def player(value):
            require(
                type(value) in (int, str) and str(value) in self.players,
                "Use the squad numbers shown in the observation",
            )
            return self.players[str(value)]

        result = action.copy()
        if isinstance(result.get("slots"), dict):
            result["slots"] = {k: player(v) for k, v in result["slots"].items()}
        for field in ("xi", "bench"):
            if isinstance(result.get(field), list):
                result[field] = [player(v) for v in result[field]]
        if result.get("sign") is not None:
            result["sign"] = player(result["sign"])
        if isinstance(result.get("subs"), list):
            result["subs"] = [
                [player(v) for v in pair] if isinstance(pair, list) else pair
                for pair in result["subs"]
            ]
        return result
