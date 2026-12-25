"""Shared football rules and the public-state-only control policy."""

from random import Random

from .config import CLUBS, COACHES, ROLES, SHAPES, SQUAD, TACTICS


class Invalid(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise Invalid(message)


def fields(obj, needed, optional=()):
    require(type(obj) is dict, "Expected an action object")
    missing = sorted(set(needed) - obj.keys())
    extra = sorted(obj.keys() - set(needed) - set(optional))
    if missing or extra:
        raise Invalid(f"Missing fields {missing}. Unsupported fields {extra}.")


def ids(items):
    require(
        type(items) is list
        and all(type(i) is str for i in items)
        and len(set(items)) == len(items),
        "Expected distinct player IDs",
    )


def tactics(plan, complete=False):
    for key, choices in TACTICS.items():
        if complete or key in plan:
            v = plan.get(key)
            require(
                type(v) is type(choices[0]) and v in choices,
                f"{key} must be one of {choices}",
            )


def shape_ok(shape, players):
    if type(shape) is not str or shape not in SHAPES:
        return False
    roles = [p["role"] for p in players]
    return roles.count("G") == 1 and all(
        roles.count(r) <= n for r, n in zip(ROLES, SHAPES[shape], strict=True)
    )


def check_selection(plan, available, *, explicit=False):
    xi, bench = plan["xi"], plan["bench"]
    ids(xi)
    ids(bench)
    require(
        len(xi) == 11 and len(bench) <= 9 and not set(xi) & set(bench),
        "Need XI and up to nine distinct reserves",
    )
    require(set(xi + bench) <= available.keys(), "Player unavailable")
    require(
        explicit or shape_ok(plan["formation"], [available[i] for i in xi]),
        "XI does not match formation",
    )
    tactics(plan, True)


def player(seed, pid, role, rating):
    rng = Random(f"{seed}:player:{pid}")
    first = rng.choice(
        "Davi Leo Hamza Kai Miro Diego Isak Matteo Lou Zak Alex Remi Oli Isaac Hari Javi Andre Santi".split()
    )
    last = rng.choice(
        "Santos Moore Chaplin Hall Adey Veiga Saito Park Costa Ahmed Fox Gil Keane Hughes Reid Adebayo Lima Patel Lake Silva".split()
    )
    return dict(
        id=pid, name=f"{first} {last}", role=role, rating=rating, fit=100, out=0, form=0
    )


def squad(seed, club, depth=SQUAD["depth"]):
    # Prefix-stable so changing depth leaves every shared player identical.
    result = {}
    for n, r in enumerate(("GDDDDMMMMFFGDMFDMFDMMDFGDMFDMM")[:depth]):
        pid = f"{club}{n + 1:02}"
        spread = SQUAD["spread"]
        rating = (
            CLUBS[club][1]
            + Random(f"{seed}:{pid}").randint(-spread, spread)
            - (n // 11) * SQUAD["reserve"]
        )
        result[pid] = player(seed, pid, r, rating)
    return result


def opening(obs, strongest=False, coach=None):
    """Pick a legal shape, then rotate on effective ability. Fees are in £m."""
    pool = [p for p in obs["squad"] if not p["out"]]

    def value(p):
        return (
            p["rating"]
            if strongest
            else p["rating"] + 0.4 * p["form"] - 0.55 * (100 - p["fit"])
        )

    sign = None
    if not strongest:

        def gain(p):
            depth = sorted(
                (value(q) for q in pool if q["role"] == p["role"]), reverse=True
            )
            index = dict(G=0, D=4, M=4, F=2)[p["role"]]
            return (
                p["grade"]
                - (depth[index] if len(depth) > index else 50)
                - 0.11 * p["fee"]
            )

        target = max(
            (p for p in obs.get("market", []) if p["fee"] <= obs["budget"]),
            key=gain,
            default=None,
        )
        if target and gain(target) > 0:
            sign = target["id"]
            pool.append(dict(target, rating=target["grade"], fit=100, form=0))
    if coach:
        formation, press, route, cover, outlet = coach
    elif strongest:
        formation, press, route, cover, outlet = (
            "4-4-2",
            "balanced",
            "central",
            "balanced",
            False,
        )
    else:
        rival = obs["scout"]
        formation, press, route, cover, outlet = COACHES[
            {
                "pressing": "counter",
                "deep": "pressing",
                "possession": "pressing",
                "counter": "possession",
            }[rival["style"]]
        ]
        if rival["route"] == "central":
            cover = "center"
        if (
            obs.get("short_rest")
            or sum(p["fit"] for p in pool) / len(pool) < SQUAD["press_minimum"]
        ):
            press = "balanced"
    groups = {
        r: sorted([p for p in pool if p["role"] == r], key=value, reverse=True)
        for r in ROLES
    }
    for s in [formation, *SHAPES]:
        xi = [
            p["id"]
            for r, n in zip(ROLES, SHAPES[s], strict=True)
            for p in groups[r][:n]
        ]
        if len(xi) == 11:
            break
    reserves = [p for p in sorted(pool, key=value, reverse=True) if p["id"] not in xi]
    bench = []
    for role in ROLES:
        pick = next((p["id"] for p in reserves if p["role"] == role), None)
        if pick:
            bench.append(pick)
    bench.extend(p["id"] for p in reserves if p["id"] not in bench)
    return dict(
        week=obs["week"],
        sign=sign,
        formation=s,
        xi=xi,
        bench=bench[:9],
        press=press,
        route=route,
        cover=cover,
        outlet=outlet,
    )


def hold(obs):
    return {"stop": obs["stop"], "hold": True}


def touchline(obs):
    changes = {}
    score = obs["score"]
    if obs["minute"] >= 60:
        if score[0] < score[1]:
            changes.update(press="high", route="wide", outlet=True)
        elif score[0] > score[1]:
            changes.update(press="low", outlet=True)
    if (
        obs["recent"]["us"]["own_third_losses"] >= 2
        or obs["opponent"]["press"] == "high"
    ):
        changes["route"] = "direct"
    entries = obs["recent"]["them"]["entries"]
    side = max(entries, key=entries.get)
    if entries[side] >= 3:
        changes["cover"] = side
    subs = []
    if obs["windows"] or obs["minute"] == 45:
        bench = list(obs["bench"])
        active = sorted(obs["xi"], key=lambda p: p["fit"] - 8 * p["yellow"])
        for p in obs["forced"] + active:
            if len(subs) >= obs["subs"]:
                break
            if p in active and (p["fit"] - 8 * p["yellow"] > 49 or obs["minute"] < 60):
                continue
            fresh = max(
                (q for q in bench if q["role"] == p["role"]),
                key=lambda q: q["rating"] + 0.35 * q["fit"],
                default=None,
            )
            if fresh and (p not in active or fresh["fit"] > p["fit"] + 12):
                subs.append([p["id"], fresh["id"]])
                bench.remove(fresh)
    changes = {k: v for k, v in changes.items() if obs["plan"][k] != v}
    if subs:
        changes["subs"] = subs
    return dict(stop=obs["stop"], **changes) if changes else hold(obs)
