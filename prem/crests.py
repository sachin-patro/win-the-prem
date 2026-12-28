"""Club crests for replays, downloaded on request and never stored in the repo."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

URL = "https://resources.premierleague.com/premierleague25/badges/{}.svg"
# The Premier League's own club numbers.
IDS = {
    "ARS": 3,
    "AVL": 7,
    "BHA": 36,
    "BOU": 91,
    "BRE": 94,
    "CHE": 8,
    "COV": 9,
    "CRY": 31,
    "EVE": 11,
    "FUL": 54,
    "HUL": 88,
    "IPS": 40,
    "LEE": 2,
    "LEI": 13,
    "LIV": 14,
    "MCI": 43,
    "MUN": 1,
    "NEW": 4,
    "NFO": 17,
    "SOU": 20,
    "SUN": 56,
    "TOT": 6,
    "WHU": 21,
    "WOL": 39,
}


def cache():
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "win-the-prem" / "crests"


def crest(club, folder):
    path = folder / f"{club}.svg"
    try:
        if not path.exists():
            with urlopen(URL.format(IDS[club]), timeout=10) as response:
                body = response.read()
            if b"<svg" not in body:
                return None
            folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return None  # The replay shows the club's short name instead.


def load(clubs, folder=None):
    folder = folder or cache()
    clubs = [c for c in clubs if c in IDS]
    with ThreadPoolExecutor(8) as pool:
        found = zip(clubs, pool.map(lambda c: crest(c, folder), clubs), strict=True)
        return {club: svg for club, svg in found if svg}
