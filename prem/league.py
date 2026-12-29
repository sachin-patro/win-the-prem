"""League calendar, scenario manifest and the three football tools."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from random import Random

from . import VERSION, config, fixtures, market, match, positions, reports, rosters
from .config import (
    BUDGETS,
    CLUBS,
    COACHES,
    FATIGUE,
    MANAGED_BUDGET,
    MARKET,
    SHAPES,
    SQUAD,
    TACTICS,
)
from .football import check_selection, fields, opening, player, require, squad

PRESETS = ("standard", "thin", "congested", "smoke", "single")
CONTROLS = ("scripted", "prematch", "live", "full")
SHORT = tuple(range(31, 37))
DEVELOPMENT = tuple(range(1, 11))
HELD_OUT = tuple(range(1001, 1011))
PANEL = ("ARS", "FUL", "IPS")
# Market 1 offers each club six generated players. Market 2 trades real players
# between the 2026/27 clubs.
SHOP, LEAGUE_MARKET = 1, 2


@dataclass(frozen=True)
class Scenario:
    seed: int = 1
    club: str = "FUL"
    preset: str = "standard"
    control: str = "full"
    budget: int | None = None
    depth: int | None = None
    injury: bool = False
    noisy: bool = False
    roster: str = "simulated"
    coaches: dict | None = None
    calendar: int | None = None
    market: int | None = None

    @property
    def setup_seed(self):
        # Calendar 1 used one seed for both the world and its matches.
        return fixtures.SETUP_SEED if self.calendar == fixtures.CALENDAR else self.seed

    @property
    def clubs(self):
        return CLUBS if self.roster == "simulated" else rosters.CURRENT

    def __post_init__(self):
        require(self.roster in ("simulated", rosters.SEASON), "Unknown roster")
        default = fixtures.CALENDAR if self.roster == rosters.SEASON else 1
        if self.calendar is None:
            object.__setattr__(self, "calendar", default)
        require(
            type(self.calendar) is int and self.calendar in (1, default),
            "Unknown calendar for roster",
        )
        newest = LEAGUE_MARKET if self.calendar == fixtures.CALENDAR else SHOP
        if self.market is None:
            object.__setattr__(self, "market", newest)
        require(
            type(self.market) is int and self.market in (SHOP, newest),
            "Unknown transfer market for calendar",
        )
        if self.budget is None:
            budget = MANAGED_BUDGET if self.market == LEAGUE_MARKET else SQUAD["budget"]
            object.__setattr__(self, "budget", budget)
        if self.coaches is None:
            object.__setattr__(
                self,
                "coaches",
                {c: list(COACHES)[i % 4] for i, c in enumerate(self.clubs)},
            )
        if self.depth is None and (self.roster == "simulated" or self.preset == "thin"):
            object.__setattr__(
                self, "depth", 16 if self.preset == "thin" else SQUAD["depth"]
            )
        require(
            self.preset in PRESETS and self.control in CONTROLS,
            "Unknown preset/control",
        )
        require(type(self.club) is str and self.club in self.clubs, "Unknown club")
        require(
            type(self.seed) is int and type(self.budget) is int and self.budget >= 0,
            "Invalid seed or budget",
        )
        require(
            self.depth is None
            or (
                type(self.depth) is int
                and 15 <= self.depth <= (30 if self.roster == "simulated" else 34)
            ),
            "Invalid depth",
        )
        require(
            type(self.noisy) is bool and type(self.injury) is bool,
            "Expected boolean levers",
        )
        require(
            type(self.coaches) is dict
            and self.coaches.keys() == self.clubs.keys()
            and all(type(v) is str and v in COACHES for v in self.coaches.values()),
            "Invalid opponent pool",
        )

    @property
    def weeks(self):
        return {"single": 1, "smoke": 2}.get(self.preset, 38)

    @property
    def windows(self):
        """Weeks that open with a transfer decision for the manager."""
        if self.market == SHOP or self.control in ("prematch", "live"):
            return ()
        return tuple(w for w in market.WEEKS if w <= self.weeks)

    @property
    def short(self):
        return SHORT if self.preset == "congested" else ()

    def manifest(self, *, engine=VERSION):
        require(engine in config.ENGINE_CONFIG, "Unknown match engine")
        settings = asdict(self)
        del settings["calendar"], settings["market"]
        extra = {}
        # Runs without this field used the generated shop.
        if self.market == LEAGUE_MARKET:
            extra.update(market=LEAGUE_MARKET, ages_sha256=market.ages_id())
        if self.calendar == fixtures.CALENDAR:
            extra.update(
                fixtures_sha256=fixtures.SHA256,
                seed_policy=dict(version=2, scope="match", setup_seed=self.setup_seed),
            )
        if self.roster == "simulated":
            # Preserve the v1 manifest and run IDs for published comparisons.
            del settings["roster"]
        else:
            extra["roster_data"] = rosters.roster_id(positions=engine == "1.2")
        return dict(
            **extra,
            version=1,
            engine=engine,
            config=config.ENGINE_CONFIG[engine],
            calendar=self.calendar,
            policy=2,
            schema=2 if engine == "1.2" else 1,
            settings=settings,
            weeks=self.weeks,
            short_rest_before=list(self.short),
            coaches={
                name: dict(zip(("formation", *TACTICS), values, strict=True))
                for name, values in COACHES.items()
            },
        )


def schedule(seed, clubs=CLUBS):
    order = list(clubs)
    Random(f"{seed}:calendar").shuffle(order)
    rounds = []
    for w in range(19):
        games = []
        for j in range(10):
            a, b = order[j], order[-1 - j]
            games.append((a, b) if (w if j == 0 else j) % 2 else (b, a))
        rounds.append(games)
        order = [order[0], order[-1], *order[1:-1]]
    return rounds + [[(a, b) for b, a in games] for games in rounds]


def standings(results, clubs=CLUBS):
    rows = {c: dict(club=c, p=0, w=0, d=0, l=0, gf=0, ga=0, gd=0, pts=0) for c in clubs}
    for home, away, x, y in results:
        for c, a, b in ((home, x, y), (away, y, x)):
            r = rows[c]
            r["p"] += 1
            r["gf"] += a
            r["ga"] += b
            r["gd"] += a - b
            r["pts"] += 3 if a > b else int(a == b)
            r["w" if a > b else "l" if a < b else "d"] += 1

    def key(r):
        return -r["pts"], -r["gd"], -r["gf"]

    table = sorted(rows.values(), key=lambda r: (key(r), r["club"]))
    for n, r in enumerate(table):
        r["rank"] = table[n - 1]["rank"] if n and key(r) == key(table[n - 1]) else n + 1
    return table


class League:
    def __init__(self, scenario=None, *, engine=VERSION):
        self.engine = engine
        scenario = scenario or Scenario()
        self.sc = deepcopy(scenario)
        self.clubs = scenario.clubs
        self.calendar = (
            fixtures.schedule()
            if scenario.calendar == fixtures.CALENDAR
            else schedule(scenario.setup_seed, self.clubs)
        )
        self.club = scenario.club
        self.squads = (
            rosters.squads(self.club, scenario.depth, positions=engine == "1.2")
            if scenario.roster == rosters.SEASON
            else {
                c: squad(
                    scenario.setup_seed,
                    c,
                    scenario.depth if c == self.club else SQUAD["depth"],
                )
                for c in self.clubs
            }
        )
        trading = scenario.market == LEAGUE_MARKET
        self.budgets = {
            c: scenario.budget
            if c == self.club
            else BUDGETS[c]
            if trading
            else SQUAD["budget"]
            for c in self.clubs
        }
        self.limits = {}
        self.moved = set()  # players who changed clubs this season
        if trading:
            ages = market.ages()
            for pool in self.squads.values():
                for i, p in pool.items():
                    p["age"] = ages[i]
            # A club that starts above the limit can stay there.
            self.limits = {
                c: max(MARKET["squad"], market.seniors(pool))
                for c, pool in self.squads.items()
            }
        self.week = 1
        self.current = None
        self.results = []
        self.signings = []
        self.news = []
        self.last_week = None
        self.full_time = None
        self.reports = {}
        self.minutes = {i: 0 for i in self.squads[self.club]}
        self.starts = {i: 0 for i in self.minutes}
        self.games = {}
        self.window = None
        self.open_window()

    @property
    def done(self):
        return self.week > self.sc.weeks

    def pairing(self, c):
        return next(g for g in self.calendar[self.week - 1] if c in g)

    def table(self):
        return standings(self.results, self.clubs)

    def open_window(self):
        self.window = None
        if self.sc.market == SHOP or self.done or self.week not in market.WEEKS:
            return
        self.window = market.Window(self, managed=self.week in self.sc.windows)
        if not self.window.managed:
            self.window.finish()

    @property
    def deciding(self):
        """The manager still has a transfer decision before this week's match."""
        return self.window is not None and not self.window.closed

    def market(self, c):
        if self.sc.market == LEAGUE_MARKET:
            return {}
        if self.week not in (1, 20) or (
            c == self.club and self.sc.control in ("prematch", "live")
        ):
            return {}
        offers = {}
        rng = Random(f"{self.sc.setup_seed}:market:{c}:{self.week}")
        roles = list("DMMFFD")
        rng.shuffle(roles)
        for k, fee in enumerate(SQUAD["fees"]):
            pid = f"{c}T{self.week}-{k}"
            grade = self.clubs[c][1] + k + SQUAD["improvement"] - 3 + rng.randint(-3, 3)
            p = player(self.sc.setup_seed, pid, roles[k], grade)
            if self.sc.roster == rosters.SEASON:
                rosters.generated_profile(p)
            error = (
                Random(f"{self.sc.setup_seed}:noise:{pid}").randint(
                    -SQUAD["noise"], SQUAD["noise"]
                )
                if c == self.club and self.sc.noisy
                else 0
            )
            offers[pid] = (
                p,
                dict(
                    id=pid,
                    name=p["name"],
                    role=p["role"],
                    grade=grade + error,
                    fee=fee,
                    **({"generated": True} if p.get("generated") else {}),
                ),
            )
        return offers

    def preview(self, c):
        return dict(
            week=self.week,
            squad=list(self.squads[c].values()),
            budget=self.budgets[c],
            market=[o for _, o in self.market(c).values()],
        )

    def remaining_fixtures(self):
        fixtures = []
        for week in range(self.week, self.sc.weeks + 1):
            home, away = next(
                pair for pair in self.calendar[week - 1] if self.club in pair
            )
            fixtures.append(
                dict(
                    week=week,
                    opponent=away if home == self.club else home,
                    home=home == self.club,
                    short_rest_before=week in self.sc.short,
                )
            )
        return fixtures

    def observe(self):
        if self.current:
            obs = match.observe(self.current)
            obs["recent_minutes"] = [
                self.current["sides"][obs["team"]]["last"] + 1,
                obs["minute"],
            ]
            return obs
        table = self.table()
        summary = dict(
            club=self.club,
            week=self.week,
            table=table,
            budget=self.budgets[self.club],
            recent=[r[:] for r in self.results if self.club in r[:2]][-5:],
            news=deepcopy(self.news),
            last_match=deepcopy(self.full_time),
        )
        if self.done:
            return dict(
                phase="complete",
                **summary,
                spend=self.sc.budget - self.budgets[self.club],
                squad=deepcopy(list(self.squads[self.club].values())),
            )
        h, a = self.pairing(self.club)
        rival = a if self.club == h else h
        if self.deciding:
            return deepcopy(
                dict(
                    phase="window",
                    opponent=rival,
                    home=h == self.club,
                    squad=list(self.squads[self.club].values()),
                    remaining_fixtures=self.remaining_fixtures(),
                    window=self.window.view(),
                    **summary,
                )
            )
        style = self.sc.coaches[rival]
        rng = Random(f"{self.sc.setup_seed}:report:{self.week}")
        if self.sc.noisy and rng.random() < 0.45:
            style = rng.choice(list(COACHES))
        scout = dict(
            style=style,
            formation=COACHES[style][0],
            press=COACHES[style][1],
            route=COACHES[style][2],
        )
        summary.update(self.preview(self.club))
        if self.sc.market == LEAGUE_MARKET:
            del summary["market"]
            if self.window:
                summary["window"] = dict(results=self.window.results)
        if self.sc.roster == rosters.SEASON:
            summary["roster"] = (
                "2026/27 GW16. FC 27 base ratings out of 99. Estimated reserves and generated players are labeled."
            )
        return deepcopy(
            dict(
                phase="prematch",
                opponent=rival,
                home=h == self.club,
                scout=scout,
                short_rest=self.week + 1 in self.sc.short,
                remaining_fixtures=self.remaining_fixtures(),
                **summary,
            )
        )

    def validate_plan(self, c, plan):
        fields(
            plan,
            ["week", "xi", "bench", "formation", *TACTICS],
            ["sign", "slots"] if self.engine == "1.2" else ["sign"],
        )
        require(type(plan["week"]) is int and plan["week"] == self.week, "Wrong week")
        pool = {i: p for i, p in self.squads[c].items() if not p["out"]}
        target = plan.get("sign")
        if target is not None:
            offers = self.market(c)
            require(
                type(target) is str and target in offers,
                "Target unavailable or window closed",
            )
            p, offer = offers[target]
            require(offer["fee"] <= self.budgets[c], "Over budget")
            pool[target] = p
        check_selection(plan, pool, explicit="slots" in plan)
        if "slots" in plan:
            positions.assign(plan["formation"], plan["xi"], pool, plan["slots"])

    def prepare(self, c, plan=None):
        if plan is None:
            plan = opening(self.preview(c), coach=COACHES[self.sc.coaches[c]])
        if plan.get("sign"):
            p, offer = self.market(c)[plan["sign"]]
            self.squads[c][p["id"]] = p
            self.budgets[c] -= offer["fee"]
            self.signings.append(dict(week=self.week, club=c, **offer))
        return match.side(c, self.squads[c], plan, engine=self.engine)

    def kickoff(self, h, a, plan=None):
        managed = (h, a).index(self.club) if self.club in (h, a) else None
        sides = [self.prepare(c, plan if c == self.club else None) for c in (h, a)]
        fid = f"{self.week:02}-{h}-{a}"
        self.games[fid] = dict(
            id=fid,
            home=h,
            away=a,
            starting=[
                dict(
                    xi=s["xi"][:],
                    bench=s["bench"][:],
                    plan=s["plan"].copy(),
                    **({"slots": positions.active(s)} if self.engine == "1.2" else {}),
                    roles={i: p["role"] for i, p in s["players"].items()},
                )
                for s in sides
            ],
        )
        if self.sc.roster == rosters.SEASON:
            for team, record in zip(sides, self.games[fid]["starting"], strict=True):
                record["names"] = {i: p["name"] for i, p in team["players"].items()}
        return match.advance(
            match.fixture(
                self.sc.seed, fid, *sides, managed=managed, engine=self.engine
            )
        )

    def submit_window(self, action):
        require(self.deciding, "Not a transfer decision")
        self.window.submit(action)
        return self.observe()

    def submit_matchweek(self, plan):
        require(
            not self.done and self.current is None and not self.deciding,
            "Not a matchweek decision",
        )
        self.validate_plan(self.club, plan)
        self.current = self.kickoff(*self.pairing(self.club), plan)
        return self.observe()

    def submit_touchline_action(self, action):
        require(self.current is not None, "Not a live decision")
        match.advance(self.current, action)
        if self.current["minute"] == 90:
            self.finish_week()
        return self.observe()

    def update(self, s, goals, conceded, starters):
        c = s["club"]
        recovery = FATIGUE["short" if self.week + 1 in self.sc.short else "recovery"]
        for i, p in self.squads[c].items():
            if p["out"]:
                p["out"] -= 1
            if s["played"].get(i):
                end = s["players"][i]
                p.update(
                    out=end["out"],
                    fit=end["fit"],
                    form=round(0.6 * p["form"] + 0.4 * (goals - conceded), 2),
                )
                if c == self.club:
                    self.minutes[i] = self.minutes.get(i, 0) + s["played"][i]
                    self.starts[i] = self.starts.get(i, 0) + int(i in starters)
                    if p["out"]:
                        self.news.append(dict(injury=i, weeks=p["out"]))
            p["fit"] = round(min(100, p["fit"] + recovery), 2)

    def cover(self, c):
        pool = self.squads[c]
        # Youth call-ups are only available if no permitted shape fits.
        counts = {
            r: sum(not p["out"] and p["role"] == r for p in pool.values())
            for r in "GDMF"
        }

        def missing(shape):
            return [
                r
                for r, n in zip("GDMF", shape, strict=True)
                for _ in range(n - counts[r])
            ]

        for role in min(map(missing, SHAPES.values()), key=len):
            n = len(pool)
            # Sales can shrink a squad below an earlier call-up's number.
            while any(f"{c}Y{n}" in squad for squad in self.squads.values()):
                n += 1
            pid = f"{c}Y{n}"
            pool[pid] = player(self.sc.setup_seed, pid, role, self.clubs[c][1] - 16)
            if self.sc.market == LEAGUE_MARKET:
                pool[pid]["age"] = 18
            if self.sc.roster == rosters.SEASON:
                rosters.generated_profile(pool[pid])
            if c == self.club:
                self.news.append(dict(callup=pid))

    def finish_week(self):
        end = match.observe(self.current)
        self.full_time = {
            k: end[k] for k in ("fixture", "team", "score", "timeline", "recent")
        }
        self.news = []
        for h, a in self.calendar[self.week - 1]:
            m = self.current if self.club in (h, a) else self.kickoff(h, a)
            goals = match.score(m)
            self.results.append([h, a, *goals])
            record = self.games[m["id"]]
            record.update(
                score=goals,
                events=m["events"],
                stats=[match.stats(m["events"], t) for t in (0, 1)],
            )
            if m is self.current:
                report = reports.full_time(self.week, record, m)
                self.reports[self.week] = report
                self.full_time.update(
                    totals=report["totals"],
                    recent_minutes=[m["sides"][m["managed"]]["last"] + 1, 90],
                )
            for t, s in enumerate(m["sides"]):
                self.update(s, goals[t], goals[1 - t], record["starting"][t]["xi"])
        self.current = None
        if self.week == 19 and self.sc.injury:
            pool = self.squads[self.club]
            regulars = sorted(
                (
                    i
                    for i in self.starts
                    if i in pool and not pool[i]["out"] and pool[i]["role"] != "G"
                ),
                key=lambda i: -self.starts[i],
            )[:5]
            pid = Random(f"{self.sc.setup_seed}:injury").choice(regulars)
            pool[pid]["out"] = 4
            self.news.append(dict(injury=pid, weeks=4, training=True))
        for c in self.clubs:
            self.cover(c)
        self.last_week = dict(
            week=self.week,
            games=list(self.games.values()),
            news=self.news,
            transfers=[s for s in self.signings if s["week"] == self.week],
            table=self.table(),
        )
        self.games = {}
        self.week += 1
        self.open_window()
