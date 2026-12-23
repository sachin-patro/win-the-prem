"""Build and read a small, frozen player snapshot. No network access during play."""

import csv
import json
from hashlib import sha256
from pathlib import Path

from .config import CLUBS
from .football import require

SEASON = "2026-27"
SOURCE = Path(__file__).with_name("data") / "2026-27-gw16.csv"
# Club ratings use the same illustrative scale as the original benchmark.
CURRENT = {c: v for c, v in CLUBS.items() if c not in ("LEI", "SOU", "WHU", "WOL")}
CURRENT.update(
    COV=("Coventry City", 68),
    HUL=("Hull City", 66),
    LEE=("Leeds United", 72),
    SUN=("Sunderland", 73),
)

# FPL classifies wide attackers as midfielders. Give these wingers forward
# slots in the simulator, including at clubs with only one listed striker.
WINGERS = {
    223340,
    248857,
    493105,
    638987,
    499604,
    513418,
    451340,
    247632,
    624773,
    242898,
    496661,
    200617,
    243298,
    482616,
    437730,
    248875,
    446008,
    176297,
    201666,
    449434,
    456512,
    510281,
    511499,
    549912,
}
# Published 2026/27 sprint peaks in km/h from the league's December roundup.
SPEED = {
    201666: 36.21,
    449434: 36.20,
    538207: 36.10,
    446008: 35.94,
    482616: 35.93,
    491279: 35.84,
    638987: 35.78,
    437730: 35.74,
    513418: 35.65,
    586309: 35.50,
    477555: 35.46,
    247632: 35.42,
    631000: 35.28,
    451284: 35.27,
    549912: 35.14,
    499604: 35.14,
    455084: 34.96,
    456512: 34.94,
    500040: 34.83,
    200617: 34.76,
    570794: 34.32,
    514254: 33.95,
}
COLUMNS = "club code name position now_cost minutes starts goals_scored expected_goals expected_assists tackles recoveries clearances_blocks_interceptions saves goals_conceded".split()


def extract(raw, destination):
    """Reduce a saved official bootstrap-static response to public football fields."""
    require(
        raw["events"][0]["deadline_time"].startswith("2026-08")
        and max(w["id"] for w in raw["events"] if w["finished"]) == 16,
        "Expected 2026/27 after GW16",
    )
    clubs = {t["id"]: t["short_name"] for t in raw["teams"]}
    require(set(clubs.values()) == CURRENT.keys(), "Unexpected clubs")
    rows = []
    for p in raw["elements"]:
        if p["removed"] or p["status"] == "u":
            continue
        name = p.get("known_name") or (p["first_name"] + " " + p["second_name"]).strip()
        rows.append(
            dict(
                p,
                club=clubs[p["team"]],
                name=name,
                position="GDMF"[p["element_type"] - 1],
            )
        )
    with destination.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(
            out, COLUMNS, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda p: (p["club"], p["code"])))


def grade(value):
    return max(20, min(99, round(value)))


def profile(row):
    """Illustrative scouting grades, shrunk toward role priors for small samples."""

    def stat(key):
        return float(row[key])

    code = int(row["code"])
    role = "F" if code in WINGERS else row["position"]
    minutes = stat("minutes")
    regular = min(1, minutes / 1200)
    trust = minutes / (minutes + 450)
    price = stat("now_cost") / 10
    premium = price - {"G": 4.5, "D": 4.5, "M": 5.5, "F": 6}[row["position"]]
    rating = grade(
        CURRENT[row["club"]][1]
        - 8
        + regular * 9
        + min(10, premium * (4 if role in "GD" else 2))
    )

    def per90(key):
        return stat(key) * 90 / (minutes + 450)

    defending = per90("tackles") + per90("clearances_blocks_interceptions")
    attacks = per90("expected_goals") + per90("expected_assists")
    # Pace outside the measured subset is a role and attacking-output proxy.
    pace = grade({"G": 42, "D": 65, "M": 69, "F": 75}[role] + min(10, attacks * 15))
    if code in SPEED:
        pace = grade(85 + (SPEED[code] - 33) * 4)
    attrs = dict(
        pace=pace,
        strength=grade(
            {"G": 74, "D": 69, "M": 62, "F": 67}[role]
            + per90("recoveries")
            + min(8, defending * 0.9)
        ),
        stamina=grade(
            66
            + regular * 13
            + trust * (min(90, minutes / max(1, stat("starts"))) - 75) * 0.14
        ),
        passing=grade(
            0.55 * rating
            + {"G": 16, "D": 23, "M": 30, "F": 24}[role]
            + min(16, per90("expected_assists") * 40)
        ),
        defending=grade(
            {"G": 25, "D": 63, "M": 48, "F": 28}[role] + min(23, defending * 2.4)
        ),
        finishing=grade(
            {"G": 20, "D": 38, "M": 55, "F": 65}[role]
            + min(30, 23 * (per90("goals_scored") + per90("expected_goals")))
        ),
    )
    if role == "G":
        attrs["keeping"] = grade(
            rating
            + 32
            * (
                (stat("saves") + 28) / (stat("saves") + stat("goals_conceded") + 40)
                - 0.70
            )
        )
    return dict(
        id=f"P{code}",
        name=row["name"],
        role=role,
        rating=rating,
        fit=100,
        out=0,
        form=0,
        attributes=attrs,
        **({"peak_kmh": SPEED[code]} if code in SPEED else {}),
    )


def generated_profile(player):
    """Role priors for fictional transfer and academy players in real squads."""
    role = player["role"]
    base = player["rating"]
    offsets = {
        "D": (-6, 2, -9, 0, -32),
        "M": (-3, -8, 0, -13, -17),
        "F": (3, -6, -9, -42, 0),
    }
    player["attributes"] = {
        k: grade(base + n)
        for k, n in zip(
            ("pace", "strength", "passing", "defending", "finishing"),
            offsets[role],
            strict=True,
        )
    }
    player["attributes"]["stamina"] = 75
    player["generated"] = True


def roster_id():
    return dict(
        snapshot="2026-27-gw16",
        grades=1,
        sha256=sha256(SOURCE.read_bytes()).hexdigest(),
    )


def squads(managed, depth):
    teams = {c: [] for c in CURRENT}
    with SOURCE.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            teams[row["club"]].append(profile(row))
    pools = {}
    for c, players in teams.items():
        players.sort(key=lambda p: -p["rating"])
        if c == managed and depth is not None:
            require(depth <= len(players), "Depth exceeds registered squad")
            # Preserve the personnel for all legal starting shapes in thin runs.
            core = [
                p
                for r, n in (("G", 1), ("D", 4), ("M", 5), ("F", 3))
                for p in [x for x in players if x["role"] == r][:n]
            ]
            players = (core + [p for p in players if p not in core])[:depth]
        pools[c] = {p["id"]: p for p in players}
    return pools


if __name__ == "__main__":
    import sys

    extract(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]))
