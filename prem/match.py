"""A resumable possession engine. Side 0 is home. Routes use the attacker's view."""

import hashlib
import struct
from copy import deepcopy

from . import VERSION, positions
from .config import ATTRIBUTES, TACTICS
from .config import BALL as B
from .config import BUILD as A
from .config import CHANCE as C
from .config import FATIGUE as F
from .config import INCIDENT as I
from .football import fields, ids, require, shape_ok, tactics, touchline

STOPS = (45, 60, 75)
REVERSE = {"left": "right", "center": "center", "right": "left", "direct": "center"}


def side(club, squad, plan, *, engine=VERSION):
    players = {i: dict(squad[i], yellow=False) for i in plan["xi"] + plan["bench"]}
    team = dict(
        club=club,
        players=players,
        xi=plan["xi"][:],
        bench=plan["bench"][:],
        plan={k: plan[k] for k in ("formation", *TACTICS)},
        forced=[],
        subs=5,
        windows=3,
        extra=2,
        last=0,
        played={i: 0 for i in players},
    )
    if engine == "1.2":
        positions.deploy(team, plan.get("slots", {}))
        team["bench"].sort()
    return team


def fixture(seed, fid, home, away, managed=0, *, engine=VERSION):
    return dict(
        engine=engine,
        seed=seed,
        id=fid,
        sides=[home, away],
        managed=managed,
        minute=0,
        events=[],
        waiting={},
    )


def log(m, team, kind, **extra):
    m["events"].append(dict(minute=m["minute"], team=team, kind=kind, **extra))


def score(m):
    result = [0, 0]
    for e in m["events"]:
        if e.get("outcome") == "goal":
            result[e["team"]] += 1
    return result


def stats(events, team):
    s = dict(
        possessions=0,
        shots=0,
        xg=0,
        goals=0,
        turnovers=0,
        own_third_losses=0,
        entries=dict(left=0, center=0, right=0),
        counters=0,
    )
    for e in events:
        if e["team"] != team or "zone" not in e:
            continue
        s["possessions"] += 1
        s["counters"] += e["counter"]
        if e["kind"] == "turnover":
            s["turnovers"] += 1
            s["own_third_losses"] += e["zone"] == "own"
        if e["zone"] == "box":
            s["entries"][REVERSE[e["route"]]] += 1
        if e["kind"] == "shot":
            s["shots"] += 1
            s["xg"] += e["xg"]
            s["goals"] += e["outcome"] == "goal"
    s["xg"] = round(s["xg"], 3)
    return s


def public_player(p):
    return dict(
        id=p["id"],
        role=p["role"],
        rating=p["rating"],
        fit=round(p["fit"], 1),
        yellow=p["yellow"],
        **({"positions": p["positions"][:]} if "positions" in p else {}),
        **{
            k: p[k]
            for k in (
                "generated",
                "peak_kmh",
                "rating_source",
                "slot",
                "position_penalty",
            )
            if k in p
        },
        **(
            {"name": p["name"], "attributes": p["attributes"].copy()}
            if "attributes" in p
            else {}
        ),
    )


def observe(m, t=None):
    if t is None:
        t = m["managed"]
    us, them = m["sides"][t], m["sides"][1 - t]
    recent = [
        e
        for e in m["events"]
        if e["minute"] > us["last"]
        or (e["minute"] == us["last"] and e["kind"] in ("change", "emergency"))
    ]
    goals = score(m)
    highlights = [e for e in recent if e["kind"] not in ("progress", "turnover")]
    # Keep incidents and all opponent adjustments, and only the latest routine chances.
    shots = [e for e in highlights if e["kind"] == "shot"][-4:]
    feed = [
        e
        for e in highlights
        if e["kind"] != "shot" or e["outcome"] == "goal" or e in shots
    ]
    return dict(
        phase="touchline" if m["minute"] < 90 else "full_time",
        fixture=m["id"],
        stop=f"{m['id']}@{m['minute']}",
        minute=m["minute"],
        reasons=m["waiting"].get(str(t), [])[:],
        team=t,
        club=us["club"],
        score=[goals[t], goals[1 - t]],
        counts=[len(us["xi"]), len(them["xi"])],
        plan=dict(us["plan"]),
        opponent=dict(club=them["club"], **them["plan"]),
        subs=us["subs"],
        windows=us["windows"],
        extra=us["extra"],
        recent=dict(us=stats(recent, t), them=stats(recent, 1 - t)),
        timeline=deepcopy(feed) if t == m["managed"] else feed,
        **{
            k: [public_player(us["players"][i]) for i in us[k]]
            for k in ("xi", "bench", "forced")
        },
    )


def validate(m, t, action):
    optional = ["hold", "subs", "formation", *TACTICS]
    if m["engine"] == "1.2":
        optional.append("slots")
    fields(action, ["stop"], optional)
    require(
        str(t) in m["waiting"] and action["stop"] == f"{m['id']}@{m['minute']}",
        "Stale or unexpected stop",
    )
    if "hold" in action:
        require(
            action["hold"] is True and len(action) == 2,
            "Hold must be explicit and exclusive",
        )
        return
    tactics(action)
    us = m["sides"][t]
    subs = action.get("subs", [])
    require(
        type(subs) is list and len(subs) <= us["subs"], "Invalid substitution count"
    )
    require(
        not subs or m["minute"] == 45 or us["windows"] > 0, "No in-play window left"
    )
    require(len(action.keys() - {"stop", "subs"}) or subs, "Submit changes or hold")
    xi = us["xi"][:]
    for pair in subs:
        require(type(pair) is list and len(pair) == 2, "Expected [off,on] pairs")
        ids(pair)
        off, on = pair
        require(
            off in us["xi"] + us["forced"] and on in us["bench"],
            "Ineligible substitution",
        )
        if off in xi:
            xi.remove(off)
        xi.append(on)
    ids([i for pair in subs for i in pair])
    shape = action.get("formation", us["plan"]["formation"])
    if "slots" in action:
        require(action["slots"], "Assign at least one slot or omit slots")
        positions.assign(shape, xi, us["players"], action["slots"], live=True)
        return
    require(
        shape_ok(shape, [us["players"][i] for i in xi]),
        "Reshuffle does not fit formation",
    )


def apply(m, t, action, kind="change"):
    us = m["sides"][t]
    subs = action.get("subs", [])
    for off, on in subs:
        if off in us["xi"]:
            us["xi"].remove(off)
        us["bench"].remove(on)
        us["xi"].append(on)
    us["subs"] -= len(subs)
    us["windows"] -= int(bool(subs) and m["minute"] != 45)
    us["plan"].update({k: v for k, v in action.items() if k in us["plan"]})
    if m["engine"] == "1.2" and (subs or "formation" in action or "slots" in action):
        positions.deploy(us, action.get("slots", {}))
    vacant = [i for i in us["forced"] if not any(i == pair[0] for pair in subs)]
    us["forced"].clear()
    us["last"] = m["minute"]
    if not action.get("hold") or vacant or kind == "emergency":
        log(
            m,
            t,
            kind,
            plan=dict(us["plan"]),
            subs=deepcopy(subs),
            xi=us["xi"][:],
            vacant=vacant,
            **({"slots": positions.active(us)} if m["engine"] == "1.2" else {}),
        )


def emergency(m, t):
    us = m["sides"][t]
    off = us["forced"][0]

    def same_role(i):
        return us["players"][i]["role"] == us["players"][off]["role"]

    fresh = max(
        filter(same_role, us["bench"]),
        key=lambda i: us["players"][i]["fit"],
        default=None,
    )
    subs = [[off, fresh]] if fresh and us["subs"] and us["windows"] else []
    # Does not reset the observation interval.
    last = us["last"]
    apply(m, t, dict(subs=subs), "emergency")
    us["last"] = last


def skill(p, attribute=None):
    rating = p["rating"]
    if attribute and "attributes" in p:
        rating += ATTRIBUTES["blend"] * (
            p["attributes"].get(attribute, rating) - rating
        )
    return rating - p.get("position_penalty", 0) - (100 - p["fit"]) * F["skill_loss"]


def drain(m, t):
    s = m["sides"][t]
    plan = s["plan"]
    rate = (
        F["base"]
        + F.get(plan["press"], 0)
        + F.get(plan["route"], 0)
        + F["shade"] * (plan["cover"] != "balanced")
        + F["outlet"] * plan["outlet"]
    )
    groups = {r: [] for r in "GDMF"}
    for i in s["xi"]:
        p = s["players"][i]
        s["played"][i] += 1
        before = p["fit"]
        fatigue = rate * (F["keeper"] if p["role"] == "G" else 1)
        if "attributes" in p:
            fatigue *= 1 + (75 - p["attributes"]["stamina"]) * ATTRIBUTES["stamina"]
        p["fit"] = max(0, before - fatigue)
        if before > F["warning"] >= p["fit"]:
            log(m, t, "fatigue", player=i)
        groups[p["role"]].append(p)
    return groups


def mean(group, attribute=None):
    return sum(skill(p, attribute) for p in group) / len(group) if group else 35


def matchup(atk, defn, route, counter, high):
    """Return buildup and shot-rate adjustments for the attacking route."""
    backs = defn["D"]
    runners = atk["F"] or atk["M"]
    long = route == "direct"
    wide = route in ("left", "right")
    build = 0
    if long:
        build += ATTRIBUTES["duel"] * (
            mean(runners, "strength") - mean(backs, "strength")
        )
        build += ATTRIBUTES["distribution"] * (
            mean(atk["G"], "kicking") - ATTRIBUTES["neutral"]
        )
    if wide or counter:
        build += ATTRIBUTES["race"] * (mean(runners, "pace") - mean(backs, "pace"))
        build += ATTRIBUTES["burst"] * (
            mean(runners, "acceleration") - mean(backs, "acceleration")
        )
    if not long:
        carriers = runners if wide else atk["M"]
        resistance = mean(backs, "defending") if wide else mean(defn["M"], "defending")
        build += (
            ATTRIBUTES["dribble"]
            * (mean(carriers, "dribbling") - resistance)
            * (1 + int(high))
        )
    creation = ATTRIBUTES["movement"] * (
        mean(runners, "positioning") - ATTRIBUTES["neutral"]
    )
    if not long:
        creation += ATTRIBUTES["vision"] * (
            mean(atk["M"], "vision") - ATTRIBUTES["neutral"]
        )
    return build, creation


def shot_edge(finish, quality, keepers):
    """How much does the striker outperform the marker and goalkeeper?"""
    if "attributes" not in finish:
        return skill(finish) - (quality + mean(keepers)) / 2
    weight = ATTRIBUTES["composure"]
    striker = (1 - weight) * skill(finish, "finishing") + weight * skill(
        finish, "composure"
    )
    keeper = sum(w * mean(keepers, k) for k, w in ATTRIBUTES["keeper"].items())
    return striker - (quality + keeper) / 2


def pick(group, draw):
    return group[int(draw * len(group))]


def card(draw, booked, high, engine=VERSION):
    """Partition one challenge draw without changing the injury or possession streams."""
    yellow = I["yellow"] + high * I["high"]
    if engine == "1.0":
        # Old event logs flagged every dismissal of a booked player as a second yellow.
        if draw < 0.001 + I["yellow"] + high * I["high"]:
            return ("red" if draw < 0.001 or booked else "yellow", booked)
    elif draw < I["red"]:
        return "red", False
    elif draw < I["red"] + yellow * (I["second_booking_factor"] if booked else 1):
        return ("red" if booked else "yellow", booked)
    return None


def possession(m, previous):
    # Indexed independent draws: no branching consumes the next event's stream.
    key = f"{m['seed']}|{m['id']}|{m['minute']}".encode()
    d = [
        n / 4294967296 for n in struct.unpack("<14I", hashlib.shake_256(key).digest(56))
    ]
    groups = [drain(m, t) for t in (0, 1)]
    plans = [s["plan"] for s in m["sides"]]
    press = [{"high": 1, "balanced": 0, "low": -1}[p["press"]] for p in plans]

    def control(t):
        mids = groups[t]["M"]
        return (
            mean(mids, "passing") * B["skill"]
            + len(mids) * B["midfield"]
            + press[t] * B["press"]
            + B["direct"] * (plans[t]["route"] == "direct")
            + B["outlet"] * plans[t]["outlet"]
            + B["missing"] * len(m["sides"][t]["xi"])
        )

    chance = 0.5 + B["home"] + control(0) - control(1)
    if previous and previous["zone"] == "own":
        chance += B["regain"] * (1 if previous["team"] else -1)
    t = int(d[0] >= chance)
    a, b = plans[t], plans[1 - t]
    atk, defn = groups[t], groups[1 - t]
    high = press[1 - t] == 1
    counter = bool(
        previous
        and previous["team"] != t
        and previous["kind"] == "turnover"
        and d[1] < B["counter"] + high * B["exposed"] + a["outlet"] * B["release"]
    )
    wing = "left" if d[3] < 0.5 else "right"
    route = (
        wing
        if a["route"] == "wide"
        else "center"
        if a["route"] == "central"
        else "direct"
    )
    if d[2] > B["preferred"]:
        route = wing if route != "left" and route != "right" else "center"
    long = route == "direct"
    edge = (mean(atk["M"], "passing") - mean(defn["M"], "passing")) * A["skill"]
    creation = 0
    if any("attributes" in p for p in atk["G"]):
        build, creation = matchup(atk, defn, route, counter, high)
        edge += build
    loss = (
        A["loss"]
        + high * A["press"]
        + long * (A["long_loss"] - high * A["bypass"])
        - edge
    )
    if d[4] < loss:
        own = A["escape"] if long else A["own"] + high * A["trapped"]
        kind = "turnover"
        zone = "own" if d[5] < own else "midfield"
        detail = {}
    else:
        defenders = defn["D"]
        lane = REVERSE[route]
        shade = b["cover"]
        if lane == "center":
            channel = defenders
        elif m["engine"] == "1.2":
            wide_slot = "LB" if lane == "left" else "RB"
            channel = [p for p in defenders if p["slot"] == wide_slot]
        else:
            channel = defenders[:1] if lane == "left" else defenders[-1:]
        quality = mean(channel, "defending")
        pressure = (
            A["shade"] if shade == lane else -A["gap"] if shade != "balanced" else 0
        )
        shot = (
            A["shot"]
            + creation
            + edge
            + counter * A["counter"]
            + high * A["high_line"]
            - (press[1 - t] == -1) * A["block"]
            - pressure
            + (4 - len(defenders)) * A["thin"]
            + (len(atk["F"]) - 2) * A["forward"]
            + b["outlet"] * A["outlet"]
            + any(p["yellow"] for p in channel) * A["yellow"]
            + (70 - quality) * A["skill"]
        )
        if d[5] < shot and (atk["F"] or atk["M"] or atk["D"] or atk["G"]):
            kind, zone = "shot", "box"
            finish = pick(
                (atk["F"] if d[6] < 0.68 else atk["M"])
                or atk["F"]
                or atk["M"]
                or atk["D"]
                or atk["G"],
                d[7],
            )
            xg = (
                C["base"]
                + counter * C["counter"]
                + (route in ("left", "right")) * C["cutback"]
                + long * C["long"]
                + C["quality"] * shot_edge(finish, quality, defn["G"])
            )
            xg = round(min(C["maximum"], max(C["minimum"], xg)), 3)
            outcome = (
                "goal"
                if d[8] < xg
                else "miss"
                if d[8] < xg + C["miss"]
                else "block"
                if d[8] < xg + C["miss"] + C["block"]
                else "save"
            )
            detail = dict(player=finish["id"], xg=xg, outcome=outcome)
        else:
            kind = "progress"
            zone = "box" if d[9] < A["entry"] else "final"
            detail = {}
    event = dict(
        team=t,
        kind=kind,
        zone=zone,
        route=route,
        counter=counter,
        pressure=b["press"],
        **detail,
    )
    log(m, **event)
    # One incident draw on this challenge. Keepers are protected from removals.
    victims = defn["D"] + defn["M"] + defn["F"]
    runners = atk["M"] + atk["D"] + atk["F"]
    p = pick(victims, d[11]) if victims else None
    sanction = card(d[10], p["yellow"], high, m["engine"]) if p else None
    if sanction:
        kind, second = sanction
        log(m, 1 - t, kind, player=p["id"], second=second, lane=REVERSE[route])
        p["yellow"] = True
        if kind == "red":
            m["sides"][1 - t]["xi"].remove(p["id"])
    elif runners:
        p = pick(runners, d[12])
        risk = I["injury"] + max(0, 55 - p["fit"]) * I["tired"]
        if d[10] > 1 - risk:
            p["out"] = 1 + int(d[13] * I["weeks"])
            log(m, t, "injury", player=p["id"], weeks=p["out"], lane=route)
            m["sides"][t]["xi"].remove(p["id"])
            m["sides"][t]["forced"].append(p["id"])
        elif d[10] > 1 - risk - I["knock"]:
            p["fit"] = max(0, p["fit"] - F["knock"])
            log(m, t, "knock", player=p["id"], lane=route)
    return event


def stops(m, before, new):
    minute = m["minute"]
    if minute == 90:
        return
    scheduled = minute in STOPS
    for t, s in enumerate(m["sides"]):
        reasons = ["scheduled"] if scheduled else []
        if any(e["kind"] == "red" for e in new):
            reasons.append("red")
        if s["forced"]:
            reasons.append("injury")
        if (
            minute >= 75
            and any(e.get("outcome") == "goal" for e in new)
            and abs(before[0] - before[1]) <= 1
        ):
            after = score(m)
            if 0 in (before[0] - before[1], after[0] - after[1]):
                reasons.append("late_goal")
        if scheduled or (reasons and s["extra"]):
            m["waiting"][str(t)] = reasons
            if not scheduled:
                s["extra"] -= 1
        elif s["forced"]:
            emergency(m, t)


def advance(m, action=None):
    """Resume to next managed stop. managed=None runs two scripted clubs."""
    t = m["managed"]
    if m["waiting"]:
        validate(m, t, action)
    else:
        require(action is None and m["minute"] == 0, "Match cannot resume")
    previous = next((e for e in reversed(m["events"]) if "zone" in e), None)
    goals = score(m)
    while m["minute"] < 90:
        # Simultaneous decisions see the same pre-action pitch.
        actions = {
            int(i): action if int(i) == t else touchline(observe(m, int(i)))
            for i in m["waiting"]
        }
        for i, decision in actions.items():
            apply(m, i, decision)
        m["waiting"].clear()
        m["minute"] += 1
        start = len(m["events"])
        previous = possession(m, previous)
        stops(m, goals, m["events"][start:])
        if previous.get("outcome") == "goal":
            goals[previous["team"]] += 1
        if str(t) in m["waiting"]:
            break
    return m
