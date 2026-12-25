"""Named formation slots. Resolve the same submitted set independently of list order."""

from functools import lru_cache
from itertools import permutations

from .config import ROLES
from .football import require

LAYOUTS = {
    "4-3-3": "GK LB LCB RCB RB LCM CDM RCM LW ST RW".split(),
    "4-4-2": "GK LB LCB RCB RB LM LCM RCM RM LS RS".split(),
    "4-5-1": "GK LB LCB RCB RB LM LCM CAM RCM RM ST".split(),
}
NATURAL = {"LCB": "CB", "RCB": "CB", "LCM": "CM", "RCM": "CM", "LS": "ST", "RS": "ST"}
LINES = {
    p: role
    for role, slots in zip(
        ROLES,
        ("GK", "LB LCB RCB RB", "LM LCM CDM CAM RCM RM", "LW ST RW LS RS"),
        strict=True,
    )
    for p in slots.split()
}


def penalty(player, slot):
    """Illustrative effective-rating cost, never a change to the source rating."""
    positions = player.get("positions")
    if not positions:
        return 0 if player.get("base_role", player["role"]) == LINES[slot] else 5
    name = NATURAL.get(slot, slot)
    if positions[0] == name:
        return 0
    return 1 if name in positions else 5


@lru_cache(maxsize=8192)
def best(costs):
    # At most five players in a line. Equal costs break in canonical slot order.
    return min(
        permutations(range(len(costs[0])), len(costs)),
        key=lambda indices: sum(row[i] for row, i in zip(costs, indices, strict=True)),
    )


def assign(shape, xi, players, pins, *, live=False):
    require(isinstance(shape, str) and shape in LAYOUTS, "Unknown formation")
    layout = LAYOUTS[shape]
    require(
        type(pins) is dict, "Use a slots object with position keys and player numbers"
    )
    require(
        pins.keys() <= set(layout), f"Unknown slot for {shape}. Use {', '.join(layout)}"
    )
    require(
        all(type(i) is str and i in xi for i in pins.values()),
        "Every slot must name a player in the proposed XI",
    )
    require(len(set(pins.values())) == len(pins), "Assign each player to only one slot")
    for slot, i in pins.items():
        require(
            (slot == "GK") == (players[i]["role"] == "G"),
            "Only a goalkeeper can occupy GK. Assign outfield players to outfield slots.",
        )
    # Fill only the remaining slots. Cross-line choices require explicit pins.
    filled = dict(pins)
    remaining = sorted(set(xi) - set(pins.values()))
    for role in ROLES:
        slots = [s for s in layout if LINES[s] == role and s not in pins]
        ids = [i for i in remaining if players[i]["role"] == role]
        reason = (
            "Reshuffle does not fit formation"
            if live
            else "XI does not match formation"
        )
        require(
            len(ids) <= len(slots) and (role != "G" or len(ids) == len(slots)),
            f"After explicit assignments, {len(ids)} unassigned {role} for {len(slots)} open {role} slots. Check slots and the proposed XI."
            if pins
            else reason,
        )
        if not ids:
            continue
        # A live player keeps their slot unless moved or the shape requires it.
        costs = tuple(
            tuple(
                penalty(players[i], s) - 50 * (players[i].get("slot") == s)
                for s in slots
            )
            for i in ids
        )
        for i, index in zip(ids, best(costs), strict=True):
            filled[slots[index]] = i
    return {slot: filled[slot] for slot in layout if slot in filled}


def deploy(team, pins):
    players = team["players"]
    assigned = assign(team["plan"]["formation"], team["xi"], players, pins, live=True)
    team["xi"] = list(assigned.values())
    for slot, i in assigned.items():
        p = players[i]
        p.setdefault("base_role", p["role"])
        p.update(slot=slot, role=LINES[slot], position_penalty=penalty(p, slot))


def active(team):
    return {team["players"][i]["slot"]: i for i in team["xi"]}
