"""Package recorded data and the offline replay UI into a portable HTML file."""

import base64
import gzip
from functools import cache
from pathlib import Path

from .config import CLUBS
from .football import player, require
from .notebook import JOURNAL
from .numbers import PLAYER_IDS, SquadNumbers
from .rosters import CURRENT
from .runner import encode, lines, read
from .scenarios import SIGNALS, friendly, load

# Embedded in the page so that a replay works offline.
FONTS = {
    "__PIXEL__": "vt323-latin-400-normal.woff2",
    "__PLEX__": "ibm-plex-mono-latin-400-normal.woff2",
    "__PLEX_BOLD__": "ibm-plex-mono-latin-600-normal.woff2",
}


def season(folder):
    info = read(folder / "manifest.json")
    result = read(folder / "result.json")
    require(result["complete"], "Replay viewer needs a completed run")
    weeks = list(lines(folder / "matches.jsonl"))
    club = info["settings"]["club"]

    # Recreate unlogged names for simulated squads and emergency call-ups.
    setup_seed = info.get("seed_policy", {}).get("setup_seed", info["settings"]["seed"])

    @cache
    def simulated_name(pid):
        return player(setup_seed, pid, "", 0)["name"]

    for week in weeks:
        if info["settings"].get("roster", "simulated") == "simulated":
            for game in week["games"]:
                for side in game["starting"]:
                    side["names"] = {i: simulated_name(i) for i in side["roles"]}
        week["decisions"] = []
        week["row"] = next(r for r in week["table"] if r["club"] == club)
        week["games"].sort(key=lambda g: (club not in (g["home"], g["away"]), g["id"]))
    numbers = (
        SquadNumbers() if info["controller"].get("player_ids") == PLAYER_IDS else None
    )
    rows = list(lines(folder / "decisions.jsonl"))
    if info["controller"].get("memory"):
        for event in lines(folder / JOURNAL):
            key = "reflection" if event["phase"] == "full_time" else "notebook"
            rows[event["decision"] - 1].setdefault(key, []).append(event)
    for d in rows:
        week = weeks[d["week"] - 1]
        week["decisions"].append(d)
        # Include reserves missing from the matchday squad for club news.
        if d["observation"]["phase"] == "prematch":
            match = week["games"][0]
            side = match["starting"][int(match["away"] == club)]
            names = side.setdefault("names", {})
            names.update({p["id"]: p["name"] for p in d["observation"]["squad"]})
            for item in week["news"]:
                if "callup" in item:
                    pid = item["callup"]
                    names[pid] = simulated_name(pid)
        if numbers and (
            info["settings"]["control"] != "prematch"
            or d["observation"]["phase"] == "prematch"
        ):
            # Keep canonical action IDs for the pitch and use squad numbers
            # for the manager's observation and decision in technical details.
            d["observation"] = numbers.observe(d["observation"])
            d["numbered_action"] = numbers.encode(d["action"])
    return dict(
        label=info["controller"].get("model", info["manager"]),
        weeks=weeks,
        settings=info["settings"],
        result=result,
    )


def scenarios(root):
    study = read(root / "touchline.json")
    cases = []
    for name in SIGNALS:
        summary = study[name]
        if "failure" in summary:
            continue
        example = read(root / f"{name}.json")
        initial = friendly(load(name)["seed"])
        starting = [
            {k: s[k] for k in ("xi", "bench", "plan")} for s in initial["sides"]
        ]
        for side, team in zip(starting, initial["sides"], strict=True):
            side["names"] = {i: p["name"] for i, p in team["players"].items()}
            side["roles"] = {i: p["role"] for i, p in team["players"].items()}
        runs = []
        for key in ("candidate", "baseline"):
            r = example[key]
            game = dict(
                home="FUL",
                away="BRE",
                starting=starting,
                events=r["events"],
                score=r["score"],
            )
            week = dict(games=[game], decisions=r["decisions"], transfers=[], news=[])
            runs.append(
                dict(
                    label=summary["manager"] if key == "candidate" else "hold",
                    weeks=[week],
                )
            )
        cases.append(dict(name=name, summary=summary, runs=runs))
    require(cases, "No completed scenarios")
    return cases


def data(root, index=1):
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
            runs=[season(root / pair[k]) for k in ("candidate", "baseline")],
        )
    if (root / "touchline.json").exists():
        return dict(cases=scenarios(root))
    return dict(runs=[season(root)])


def render(root, index=1, output=None):
    root = Path(root)
    bundle = dict(
        **data(root, index), clubs={c: v[0] for c, v in (CLUBS | CURRENT).items()}
    )
    payload = base64.b64encode(gzip.compress(encode(bundle).encode(), mtime=0)).decode()
    web = Path(__file__).with_name("web")
    style = (web / "replay.css").read_text()
    for marker, font in FONTS.items():
        encoded = base64.b64encode((web / "fonts" / font).read_bytes()).decode()
        style = style.replace(marker, encoded)
    template = (
        (web / "replay.html")
        .read_text()
        .replace("__STYLE__", style)
        .replace("__SCRIPT__", (web / "replay.js").read_text())
    )
    path = Path(output) if output else root / "replay.html"
    path.write_text(template.replace("__BUNDLE__", payload))
    return path.resolve()
