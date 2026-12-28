"""The reference manager that every candidate is scored against.

It sees only the public observation. Rival clubs keep their own coaching
presets and touchline rules in football.py, so changing this file changes
the yardstick without changing the opposition.
"""

from collections import Counter

from .config import SHAPES
from .football import hold, opening

# Bump when a decision below changes. Manifests record it, so seasons scored
# against different reference managers are never mixed.
REFERENCE = 3
PLAN = ("4-5-1", "balanced", "wide", "balanced", False)
TIREDNESS = 0.55  # Same discount that opening() uses to rotate the XI.
UPGRADE = 2
BID = 0.9  # Share of the asking price in a first bid.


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
        # Ties go to the first player listed, whatever their ids look like.
        gain, off, on = max(
            (
                (worth(q) - worth(p), p["id"], q["id"])
                for p in active.values()
                for q in bench.values()
                if p["role"] == q["role"]
            ),
            key=lambda swap: swap[0],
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


def lineup(ratings, shape):
    """Ratings of the best eleven per role, lowest first."""
    return {
        role: sorted(ratings.get(role, []))[-count:]
        for role, count in zip("GDMF", SHAPES[shape], strict=True)
    }


def level(ratings):
    eleven = [r for line in lineup(ratings, "4-3-3").values() for r in line]
    return sum(eleven) / len(eleven)


def by_role(players):
    ratings = {}
    for p in players:
        ratings.setdefault(p["role"], []).append(p["rating"])
    return ratings


def purchases(obs):
    """Buy the biggest affordable improvement to the usual line-up, then repeat."""
    window = obs["window"]
    market = window["market"]
    ours = by_role(obs["squad"])
    starters = lineup(ours, PLAN[0])
    strength = level(ours)
    budget = obs["budget"]
    places = window["senior_limit"] - window["seniors"]
    counters = {r["id"]: r["counter"] for r in window["results"] if "counter" in r}
    pool = []
    for club, rows in market["clubs"].items():
        players = [dict(zip(market["columns"], row, strict=True)) for row in rows]
        theirs = by_role(players)
        stars = lineup(theirs, "4-3-3")
        # A stronger club's first choices won't come.
        out_of_reach = level(theirs) - strength >= 5
        for p in players:
            star = p["rating"] >= stars[p["role"]][0]
            if not p["out"] and not (star and out_of_reach):
                bid = counters.get(p["id"], max(1, round(p["price"] * BID)))
                pool.append(dict(p, club=club, bid=bid))
    buy, clubs = [], Counter()
    while True:
        options = [
            (p["rating"] - starters[p["role"]][0], -p["bid"], p["name"], p)
            for p in pool
            if p["bid"] <= budget
            and p["rating"] - starters[p["role"]][0] >= UPGRADE
            and clubs[p["club"]] < 2
            and (places > 0 or p["age"] is not None and p["age"] < 22)
        ]
        if not options:
            return buy
        best = max(options)[-1]
        pool.remove(best)
        buy.append(dict(id=best["id"], bid=best["bid"]))
        budget -= best["bid"]
        clubs[best["club"]] += 1
        places -= best["age"] is None or best["age"] >= 22
        line = starters[best["role"]]
        starters[best["role"]] = sorted([*line[1:], best["rating"]])


def sales(obs):
    """Accept offers for players the usual line-up and its cover can spare."""
    window = obs["window"]
    squad = {p["id"]: p for p in obs["squad"]}
    sell = []
    for offer in window["offers"]:
        p = squad[offer["id"]]
        line = sorted(
            (q["rating"] for q in squad.values() if q["role"] == p["role"]),
            reverse=True,
        )
        needed = SHAPES[PLAN[0]]["GDMF".index(p["role"])] + 1
        if len(line) > needed and p["rating"] <= line[needed]:
            if len(sell) < window["sales_left"]:
                sell.append(dict(id=p["id"], accept=True))
                del squad[p["id"]]
    return sell


def trade(obs):
    window = obs["window"]
    if window["stage"] == "enter":
        return dict(week=obs["week"], enter=True)
    action = dict(week=obs["week"], round=window["round"])
    if sell := sales(obs):
        action["sell"] = sell
    if buy := purchases(obs):
        action["buy"] = buy
    return action if buy or sell else dict(action, done=True)


def reference(obs):
    if obs["phase"] == "window":
        return trade(obs)
    if obs["phase"] == "prematch":
        return opening(obs, coach=PLAN)
    changes = {}
    if obs["plan"]["press"] != press(obs):
        changes["press"] = press(obs)
    if subs := substitutions(obs):
        changes["subs"] = subs
    return dict(stop=obs["stop"], **changes) if changes else hold(obs)
