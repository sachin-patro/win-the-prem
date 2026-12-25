"""Frozen numerical player ratings and reproducible, ID-only import."""

import csv
from hashlib import sha256
from pathlib import Path

from .football import require

RATINGS = Path(__file__).with_name("data") / "fc27.csv"
POSITIONS = RATINGS.with_name("positions.csv")
NATURAL = frozenset("GK LB CB RB LM CM CDM CAM RM LW ST RW".split())
# The two source schemas use distinct column names for the same attributes.
OUTFIELD = {
    "pace": "pace",
    "strength": "power_strength",
    "passing": "passing",
    "defending": "defending",
    "finishing": "attacking_finishing",
    "dribbling": "dribbling",
    "acceleration": "movement_acceleration",
    "vision": "mentality_vision",
    "composure": "mentality_composure",
    "positioning": "mentality_positioning",
}
KEEPERS = {
    key: "goalkeeping_" + key
    for key in ("reflexes", "diving", "handling", "positioning", "kicking")
}
EXTRA_COLUMNS = {
    "pace": "pac",
    "passing": "pas",
    "defending": "def",
    "dribbling": "dri",
}
# Launch snapshot lacks these two players. Pin the base items, excluding boosts.
SUPPLEMENT = {"209658": "50541306", "235026": "235026"}
COLUMNS = list(
    dict.fromkeys(["code", "ea_id", "rating", "stamina", *OUTFIELD, *KEEPERS])
)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def load():
    ratings = {}
    seen = set()
    for row in read_csv(RATINGS):
        code, ea_id = row.pop("code"), row.pop("ea_id")
        require(code not in ratings and ea_id not in seen, "Duplicate FC 27 identity")
        seen.add(ea_id)
        numbers = {k: int(v) for k, v in row.items() if v}
        require(all(1 <= v <= 99 for v in numbers.values()), "Invalid FC 27 field")
        ratings[code] = (int(ea_id), numbers.pop("rating"), numbers)
    return ratings


def load_positions():
    profiles = {}
    for row in read_csv(POSITIONS):
        code = row["code"]
        names = row["positions"].split()
        require(
            code not in profiles
            and names
            and len(set(names)) == len(names)
            and set(names) <= NATURAL,
            "Invalid player positions",
        )
        profiles[code] = names
    return profiles


def rebuild(primary, supplement, output, positions_output=None):
    """Reuse reviewed identity columns. Fail if either upstream version changes."""
    for path, digest in (
        (primary, "e2fe9d848fa21b04f0b76d851a94ad2d44b8a8c695bc202d4e0f1f5843db1264"),
        (
            supplement,
            "1abaebe45d9ee7448667638c0fa96e8b4f2af710fe608cd0a6ba9b1bb4817eeb",
        ),
    ):
        require(
            sha256(path.read_bytes()).hexdigest() == digest, "Unexpected source file"
        )
    ids = {x["ea_id"]: x["code"] for x in read_csv(RATINGS) if x["ea_id"]}
    records = {}
    positions = {}
    for p in read_csv(primary):
        i = p["player_id"]
        if i not in ids:
            continue
        require(
            p["edition"] == "fc27" and p["gender"] == "Men's Football",
            "Wrong edition or competition",
        )
        positions[i] = [p["position"], *p["alternate_positions"].split()]
        fields = KEEPERS if p["position"] == "GK" else OUTFIELD
        require(i not in records, "Duplicate source identity")
        records[i] = dict(
            code=ids[i],
            ea_id=i,
            rating=p["overall_rating"],
            stamina=p["power_stamina"],
            **{k: p[v] for k, v in fields.items()},
        )
    for p in read_csv(supplement):
        i = p["base_id"]
        if SUPPLEMENT.get(i) != p["stats_id"]:
            continue
        require(i not in records and i in ids, "Unexpected supplemental record")
        # The supplemental export can put a foot marker in the final alternate column.
        positions[i] = [
            p["position"],
            *[
                p[k]
                for k in ("position_alt", "position_alt_2", "position_alt_3")
                if p[k] not in ("", "L", "R")
            ],
        ]
        records[i] = dict(
            code=ids[i],
            ea_id=i,
            rating=p["rating"],
            stamina=p["stamina"],
            **{k: p[EXTRA_COLUMNS.get(k, k)] for k in OUTFIELD},
        )
    require(records.keys() == ids.keys(), "Missing FC 27 identity")
    with output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records[i] for i in ids)
    if positions_output:
        with positions_output.open("w", encoding="utf-8", newline="") as f:
            positions_csv = csv.writer(f, lineterminator="\n")
            positions_csv.writerow(["code", "positions"])
            for i, code in ids.items():
                require(set(positions[i]) <= NATURAL, "Unknown position")
                positions_csv.writerow([code, " ".join(dict.fromkeys(positions[i]))])


if __name__ == "__main__":
    import sys

    rebuild(*map(Path, sys.argv[1:]))
