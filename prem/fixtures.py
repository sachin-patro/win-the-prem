"""Published 2026/27 rounds. See data/README.md for source and reproduction."""

import csv
from hashlib import sha256
from pathlib import Path

from .football import require

SOURCE = Path(__file__).with_name("data") / "2026-27-fixtures.csv"
SHA256 = "7cfb66cffeea7ab39dbc523fa7e6204a2dd6ca4092d862c68e80a31a20f17f64"
CALENDAR = 2
SETUP_SEED = 1


def schedule():
    raw = SOURCE.read_bytes()
    require(sha256(raw).hexdigest() == SHA256, "Unexpected 2026/27 fixture snapshot")
    rounds = [[] for _ in range(38)]
    for row in csv.DictReader(raw.decode("ascii").splitlines()):
        rounds[int(row["week"]) - 1].append((row["home"], row["away"]))
    return rounds
