"""Build and read a small, frozen player snapshot. No network access during play."""

import csv
import json
from hashlib import sha256
from pathlib import Path
from statistics import median

from . import fc27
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


def role(row):
    return "F" if int(row["code"]) in WINGERS else row["position"]


def reserve_grades(rows, ratings):
    """Position medians from rated reserves, exclusively for missing identities."""
    result = {}
    for r in "GDMF":
        sample = [
            ratings[p["code"]]
            for p in rows
            if role(p) == r
            and int(p["minutes"]) <= 90
            and p["code"] in ratings
            and ratings[p["code"]][1] <= 70
        ]
        require(bool(sample), "Missing reserve sample")
        result[r] = (
            round(median(ovr for _, ovr, _ in sample)),
            {
                k: round(median(attrs[k] for _, _, attrs in sample))
                for k in sample[0][2]
            },
        )
    return result


def profile(row, ratings, reserves):
    code = row["code"]
    r = role(row)
    if code in ratings:
        _, rating, attrs = ratings[code]
        source = "FC27"
    else:
        rating, attrs = reserves[r]
        source = "estimated"
    expected = fc27.KEEPERS if r == "G" else fc27.OUTFIELD
    require(
        set(attrs) == {"stamina", *expected},
        "Incomplete or incompatible ratings for " + code,
    )
    return dict(
        id=f"P{code}",
        name=row["name"],
        role=r,
        rating=rating,
        fit=100,
        out=0,
        form=0,
        attributes=attrs.copy(),
        rating_source=source,
        **({"peak_kmh": SPEED[int(code)]} if int(code) in SPEED else {}),
    )


def generated_profile(player):
    """Fictional recruits and academy players do not have EA identities."""
    offsets = {
        "G": (0, 0, -1, -1, -2),
        "D": (-6, 2, -9, 0, -32, -13, -7, -13, -6, -18),
        "M": (-3, -8, 0, -13, -17, 0, -3, 0, -3, -8),
        "F": (3, -6, -9, -42, 0, -2, 3, -9, -3, 0),
    }
    keeper = player["role"] == "G"
    fields = fc27.KEEPERS if keeper else fc27.OUTFIELD
    player["attributes"] = {
        k: max(1, min(99, player["rating"] + n))
        for k, n in zip(fields, offsets[player["role"]], strict=True)
    }
    player["attributes"]["stamina"] = 29 if keeper else 75
    player["generated"] = True
    player["rating_source"] = "generated"


def roster_id(*, positions=True):
    return dict(
        snapshot="2026-27-gw16",
        grades=2,
        **(
            {"positions_sha256": sha256(fc27.POSITIONS.read_bytes()).hexdigest()}
            if positions
            else {}
        ),
        ratings="FC27",
        ratings_sha256=sha256(fc27.RATINGS.read_bytes()).hexdigest(),
        sha256=sha256(SOURCE.read_bytes()).hexdigest(),
    )


def squads(managed, depth, *, positions=True):
    teams = {c: [] for c in CURRENT}
    rows = list(fc27.read_csv(SOURCE))
    ratings = fc27.load()
    require(
        ratings.keys() <= {p["code"] for p in rows}, "Rating without a roster entry"
    )
    profiles = fc27.load_positions() if positions else {}
    if positions:
        require(profiles.keys() == ratings.keys(), "Missing FC 27 positions")
    reserves = reserve_grades(rows, ratings)
    for row in rows:
        player = profile(row, ratings, reserves)
        if positions:
            player["positions"] = profiles.get(row["code"], [])
        teams[row["club"]].append(player)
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
