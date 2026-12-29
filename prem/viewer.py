"""Package a finished run and the offline replay page into one HTML file."""

import base64
import gzip
from functools import cache
from pathlib import Path

from .config import CLUBS
from .football import player, require
from .notebook import DOCUMENT, JOURNAL, execute
from .numbers import PLAYER_IDS, SquadNumbers
from .rosters import CURRENT
from .runner import encode, lines, read
from .scenarios import SIGNALS, friendly, load
from .trace import TRACE

# The page works offline, so it carries its heading font.
FONTS = dict(__FONT__="archivo.woff2", __FONT_EXT__="archivo-ext.woff2")
RULES = ("strongest", "adaptive", "hold")


def managed(week, club):
    return next(g for g in week["games"] if club in (g["home"], g["away"]))


def notebook(folder, info):
    """The notebook's versions, and what each decision read, asked for and changed."""
    versions = [""]
    visits = {}
    for event in lines(folder / JOURNAL):
        reflection = event["phase"] == "full_time"
        key = event["decision"], reflection
        visit = visits.setdefault(key, dict(before=len(versions) - 1, events=[]))
        visit["events"].append(dict(request=event["request"], result=event["result"]))
        if "error" not in event["result"] and event["request"].get("op") != "report":
            text, _ = execute(
                versions[-1],
                event["request"],
                reflection,
                policy=info["controller"]["memory"],
            )
            if text != versions[-1]:
                versions.append(text)
        visit["after"] = len(versions) - 1
    require(
        versions[-1] == (folder / DOCUMENT).read_bytes().decode(),
        "Notebook does not match its journal",
    )
    return versions, visits


def transfers(club, signings, decisions, weeks):
    """The managed club's transfer windows, with how each player did afterwards."""

    def afterwards(deal):
        """Starts and goals for the player's new club from the week they moved."""
        starts = goals = 0
        played = [w for w in weeks if w["week"] >= deal["week"]]
        for week in played:
            game = managed(week, deal["club"])
            team = int(game["away"] == deal["club"])
            starts += deal["id"] in game["starting"][team]["xi"]
            goals += sum(
                e.get("outcome") == "goal" and e.get("player") == deal["id"]
                for e in game["events"]
            )
        return dict(starts=starts, goals=goals, matches=len(played))

    windows = {}
    prices = {}
    for d in decisions:
        obs = d["observation"]
        week = d["week"]
        if obs["phase"] == "window":
            window = windows.setdefault(
                week, dict(week=week, entered=False, before=obs["budget"], talks={})
            )
            window["entered"] |= obs["window"]["stage"] == "trade"
            prices.update(
                {(week, o["id"]): o["price"] for o in obs["window"]["offers"]}
            )
            market = obs["window"].get("market", dict(columns=[], clubs={}))
            for row in (r for rows in market["clubs"].values() for r in rows):
                listed = dict(zip(market["columns"], row, strict=True))
                prices[week, listed["id"]] = listed["price"]
            for offer in obs["window"]["offers"]:
                window["talks"]["sell", offer["id"]] = dict(offer, kind="sell")
        elif obs["phase"] == "prematch" and week in windows:
            windows[week]["after"] = obs["budget"]
        if obs["phase"] != "touchline" and week in windows:
            for r in obs["window"].get("results", []):
                talks = windows[week]["talks"]
                talks[r["kind"], r["id"]] = talks.get((r["kind"], r["id"]), {}) | r
    deals = []
    for s in signings:
        if club not in (s["club"], s.get("seller")):
            continue
        deals.append(
            dict(
                {k: s.get(k) for k in ("week", "id", "name", "role", "fee")},
                kind="buy" if s["club"] == club else "sell",
                club=s.get("seller") if s["club"] == club else s["club"],
                rating=s.get("rating", s.get("grade")),
                price=prices.get((s["week"], s["id"])),
                **afterwards(s),
            )
        )
    for week in {d["week"] for d in deals} - windows.keys():
        windows[week] = dict(week=week, entered=True, talks={})
    return [
        dict(
            {k: v for k, v in w.items() if k != "talks"},
            deals=[d for d in deals if d["week"] == week],
            # Talks that ended without a transfer, each with its last answer.
            missed=[
                {
                    k: t.get(k)
                    for k in (
                        "kind",
                        "name",
                        "club",
                        "outcome",
                        "bid",
                        "offer",
                        "counter",
                    )
                }
                for t in w["talks"].values()
                if t.get("fee") is None and "outcome" in t
            ],
        )
        for week, w in sorted(windows.items())
    ]


def season(folder):
    """One manager's matches, each with its decisions in order."""
    info = read(folder / "manifest.json")
    result = read(folder / "result.json")
    require(result["complete"], "Replay viewer needs a completed run")
    settings = info["settings"]
    club = settings["club"]
    setup_seed = info.get("seed_policy", {}).get("setup_seed", settings["seed"])

    # Simulated squads and emergency call-ups are not named in the match log.
    @cache
    def simulated_name(pid):
        return player(setup_seed, pid, "", 0)["name"]

    weeks = []
    matches = list(lines(folder / "matches.jsonl"))
    decisions = list(lines(folder / "decisions.jsonl"))
    windows = transfers(club, result["signings"], decisions, matches)
    for week in matches:
        game = managed(week, club)
        if settings.get("roster", "simulated") == "simulated":
            for side in game["starting"]:
                side["names"] = {i: simulated_name(i) for i in side["roles"]}
        row = next(r for r in week["table"] if r["club"] == club)
        weeks.append(dict(game=game, row=row, table=week["table"], decisions=[]))

    trace = list(lines(folder / TRACE)) if (folder / TRACE).exists() else []
    replies = {}
    for event in trace:
        if event["event"] == "reply":
            key = event["decision"], event["phase"] == "full_time"
            replies.setdefault(key, []).append(
                {k: event[k] for k in ("model", "reasoning", "answer")}
            )
    memory = info["controller"].get("memory")
    versions, visits = notebook(folder, info) if memory else ([], {})
    numbers = (
        SquadNumbers() if info["controller"].get("player_ids") == PLAYER_IDS else None
    )
    current = 0
    for index, d in enumerate(decisions, 1):
        week = weeks[d["week"] - 1]
        obs = d["observation"]
        if obs["phase"] == "prematch":
            # Name reserves outside the matchday squad, who can still be called up.
            game = week["game"]
            side = game["starting"][int(game["away"] == club)]
            side.setdefault("names", {}).update(
                {p["id"]: p["name"] for p in obs["squad"]}
            )
            # Where the chosen lineup starts, including positions left to the engine.
            d["slots"] = side.get("slots")
        if numbers and (
            settings["control"] != "prematch" or obs["phase"] == "prematch"
        ):
            # Show the manager's view, which identifies players by squad number.
            d["observation"] = numbers.observe(obs)
            d["action"] = numbers.encode(d["action"])
            d.update(numbers.encode(dict(slots=d.get("slots") or {})))
        if memory:
            for key, reflection in (("notebook", False), ("review", True)):
                visit = visits.get((index, reflection))
                heard = replies.get((index, reflection), [])
                if reflection and not visit and not heard:
                    continue
                visit = visit or dict(before=current, after=current, events=[])
                current = visit["after"]
                d[key] = dict(visit, replies=heard)
        week["decisions"].append(d)
    return dict(
        # The match journal uses canonical IDs even when the manager saw numbers.
        playerIds=numbers.players if numbers else {},
        manager=info["manager"],
        label=info["controller"].get("model", info["manager"]),
        rules=info["manager"] in RULES,
        started=trace[0]["at"] if trace else None,
        notebooks=versions,
        weeks=weeks,
        transfers=windows,
        settings=settings,
        result={
            k: result.get(k)
            for k in ("record", "calls", "cost", "attempts", "invalid", "decisions")
        },
    )


def points(folder):
    """The baseline manager only sets the bar, so keep its table row per match."""
    club = read(folder / "manifest.json")["settings"]["club"]
    return [
        next(r for r in week["table"] if r["club"] == club)
        for week in lines(folder / "matches.jsonl")
    ]


def scenarios(root):
    study = read(root / "touchline.json")
    cases = []
    for name in SIGNALS:
        summary = study[name]
        if "failure" in summary:
            continue
        example = read(root / f"{name}.json")["candidate"]
        starting = []
        for team in friendly(load(name)["seed"])["sides"]:
            side = {k: team[k] for k in ("xi", "bench", "plan")}
            side["names"] = {i: p["name"] for i, p in team["players"].items()}
            side["roles"] = {i: p["role"] for i, p in team["players"].items()}
            starting.append(side)
        game = dict(
            home="FUL",
            away="BRE",
            starting=starting,
            events=example["events"],
            score=example["score"],
        )
        cases.append(
            dict(
                name=name,
                summary=summary,
                weeks=[dict(game=game, decisions=example["decisions"])],
            )
        )
    require(cases, "No completed scenarios")
    return cases


def data(root, index=1):
    root = Path(root)
    if (root / "report.json").exists():
        report = read(root / "report.json")
        require(1 <= index <= len(report["pairs"]), "Pair index outside report")
        pair = report["pairs"][index - 1]
        require(pair.get("status") != "not_started", "This pair has not started")
        require(
            pair.get("status") != "incomplete", "Replay viewer needs a completed pair"
        )
        return dict(
            pair=pair,
            mean=report["mean"],
            n=report["n"],
            run=season(root / pair["candidate"]),
            baseline=points(root / pair["baseline"]),
        )
    if (root / "touchline.json").exists():
        return dict(cases=scenarios(root))
    return dict(run=season(root))


def render(root, index=1, output=None, crests=None):
    """Write the page. `crests` maps club codes to SVG text, such as crests.load."""
    root = Path(root)
    bundle = data(root, index)
    weeks = [w for run in bundle.get("cases") or [bundle["run"]] for w in run["weeks"]]
    # Even a one-match sample has a full league table.
    codes = {w["game"][side] for w in weeks for side in ("home", "away")}
    codes.update(row["club"] for w in weeks for row in w.get("table", []))
    bundle["clubs"] = {c: v[0] for c, v in (CLUBS | CURRENT).items()}
    bundle["crests"] = crests(sorted(codes)) if crests else {}
    payload = base64.b64encode(gzip.compress(encode(bundle).encode(), mtime=0)).decode()
    web = Path(__file__).with_name("web")
    # The HTML travels independently of the checkout or Harbor task.
    license_text = (web.parent.parent / "LICENSE").read_text()
    font_license = (web / "archivo-LICENSE.txt").read_text()
    style = (
        f"/*\n{license_text}\n{font_license}\n*/\n" + (web / "replay.css").read_text()
    )
    for name, file in FONTS.items():
        font = base64.b64encode((web / file).read_bytes()).decode()
        style = style.replace(name, font)
    script = "\n".join(
        (web / name).read_text()
        for name in ("decisions.js", "season.js", "match.js", "replay.js")
    )
    template = (
        (web / "replay.html")
        .read_text()
        .replace("__STYLE__", style)
        .replace("__SCRIPT__", script)
    )
    path = Path(output) if output else root / "replay.html"
    path.write_text(template.replace("__BUNDLE__", payload))
    return path.resolve()
