"""Versioned simulation parameters. Regenerate snapshots after tuning."""

VERSION = "1.3"
ENGINE_CONFIG = {"1.0": "1.1", "1.1": "1.2", "1.2": VERSION}
CLUBS = {
    "ARS": ("Arsenal", 84),
    "AVL": ("Aston Villa", 78),
    "BOU": ("Bournemouth", 73),
    "BRE": ("Brentford", 73),
    "BHA": ("Brighton", 75),
    "CHE": ("Chelsea", 80),
    "CRY": ("Crystal Palace", 73),
    "EVE": ("Everton", 70),
    "FUL": ("Fulham", 74),
    "IPS": ("Ipswich Town", 66),
    "LEI": ("Leicester City", 68),
    "LIV": ("Liverpool", 84),
    "MCI": ("Manchester City", 85),
    "MUN": ("Manchester United", 77),
    "NEW": ("Newcastle United", 79),
    "NFO": ("Nottingham Forest", 72),
    "SOU": ("Southampton", 65),
    "TOT": ("Tottenham Hotspur", 78),
    "WHU": ("West Ham United", 73),
    "WOL": ("Wolves", 71),
}
ROLES = "GDMF"
SHAPES = {"4-3-3": (1, 4, 3, 3), "4-4-2": (1, 4, 4, 2), "4-5-1": (1, 4, 5, 1)}
TACTICS = {
    "press": ("low", "balanced", "high"),
    "route": ("central", "wide", "direct"),
    "cover": ("left", "center", "right", "balanced"),
    "outlet": (True, False),
}
COACHES = {
    "pressing": ("4-3-3", "high", "wide", "balanced", False),
    "possession": ("4-5-1", "balanced", "central", "center", False),
    "counter": ("4-4-2", "balanced", "direct", "balanced", True),
    "deep": ("4-5-1", "low", "wide", "center", True),
}
# One possession per minute. All chance modifiers are additive.
FATIGUE = dict(
    base=0.37,
    high=0.19,
    low=-0.08,
    wide=0.04,
    direct=0.015,
    shade=0.02,
    outlet=0.03,
    keeper=0.32,
    knock=8,
    warning=40,
    skill_loss=0.30,
    recovery=34,
    short=21,
)
BALL = dict(
    home=0.035,
    skill=0.006,
    midfield=0.027,
    press=0.052,
    direct=-0.075,
    missing=0.04,
    outlet=-0.018,
    preferred=0.68,
    counter=0.13,
    exposed=0.21,
    release=0.17,
    regain=0.22,
)
BUILD = dict(
    loss=0.29,
    press=0.17,
    bypass=0.16,
    long_loss=0.07,
    own=0.19,
    trapped=0.45,
    escape=0.11,
    skill=0.006,
    shot=0.39,
    high_line=0.055,
    block=0.045,
    counter=0.13,
    shade=0.145,
    gap=0.055,
    thin=0.065,
    forward=0.033,
    outlet=0.035,
    yellow=0.035,
    entry=0.36,
)
CHANCE = dict(
    base=0.102,
    counter=0.048,
    cutback=0.029,
    long=-0.025,
    quality=0.0019,
    miss=0.42,
    block=0.22,
    minimum=0.025,
    maximum=0.45,
)
INCIDENT = dict(
    yellow=0.046,
    red=0.0008,
    second_booking_factor=0.12,
    knock=0.012,
    injury=0.006,
    tired=0.00014,
    high=0.013,
    weeks=4,
)
SQUAD = dict(
    depth=24,
    budget=45,
    spread=4,
    reserve=5,
    noise=8,
    fees=(12, 18, 24, 32, 38, 48),
    improvement=5,
    press_minimum=93,
)

# 2026/27 scouting model. Legacy rosters have no attribute adjustments.
ATTRIBUTES = dict(
    blend=0.55,
    duel=0.003,
    race=0.0035,
    stamina=0.006,
    distribution=0.002,
    burst=0.002,
    dribble=0.0025,
    vision=0.003,
    movement=0.0025,
    composure=0.30,
    neutral=75,
    keeper=dict(reflexes=0.35, diving=0.25, handling=0.15, positioning=0.25),
)
