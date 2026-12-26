"""The reference manager that every candidate is scored against.

It sees only the public observation. Rival clubs keep their own coaching
presets and touchline rules in football.py, so changing this file changes
the yardstick without changing the opposition.
"""

from .football import hold, opening

# Bump when a decision below changes. Manifests record it, so seasons scored
# against different reference managers are never mixed.
REFERENCE = 2
PLAN = ("4-5-1", "balanced", "wide", "balanced", False)
TIREDNESS = 0.55  # Same discount that opening() uses to rotate the XI.
UPGRADE = 2


def worth(p):
    return p["rating"] - TIREDNESS * (100 - p["fit"])


def substitutions(obs):
    """Replace injuries first, then make the clearest upgrades from the hour."""
    if not obs["windows"] and obs["minute"] != 45:
        return []
    bench = {p["id"]: p for p in obs["bench"]}
    active = {p["id"]: p for p in obs["xi"] if p["role"] != "G"}
    subs = []
    for p in obs["forced"]:
        fresh = [q for q in bench.values() if q["role"] == p["role"]]
        if fresh and len(subs) < obs["subs"]:
            on = max(fresh, key=worth)
            subs.append([p["id"], on["id"]])
            del bench[on["id"]]
    while obs["minute"] >= 60 and len(subs) < obs["subs"]:
        gain, off, on = max(
            (
                (worth(q) - worth(p), p["id"], q["id"])
                for p in active.values()
                for q in bench.values()
                if p["role"] == q["role"]
            ),
            default=(0, None, None),
        )
        if gain <= UPGRADE:
            break
        subs.append([off, on])
        del active[off], bench[on]
    return subs


def press(obs):
    """Drop off to protect a late lead and press high to chase a late goal."""
    us, them = obs["score"]
    if obs["minute"] >= 60 and us > them:
        return "low"
    if obs["minute"] >= 75 and us < them:
        return "high"
    return "balanced"


def reference(obs):
    if obs["phase"] == "prematch":
        return opening(obs, coach=PLAN)
    changes = {}
    if obs["plan"]["press"] != press(obs):
        changes["press"] = press(obs)
    if subs := substitutions(obs):
        changes["subs"] = subs
    return dict(stop=obs["stop"], **changes) if changes else hold(obs)
