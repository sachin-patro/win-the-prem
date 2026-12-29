"""The transfer market between the 20 clubs of the 2026/27 league.

Every signing takes a real player from another club. Fixed rules decide each
deal, and rival clubs follow a fixed policy, so the same bids always give the
same result. All money is in whole £m.
"""

import csv
from collections import Counter
from datetime import date
from hashlib import sha256
from math import ceil
from pathlib import Path
from random import Random

from .config import COACHES, MARKET, SHAPES
from .football import fields, require

AGES = Path(__file__).with_name("data") / "2026-27-ages.csv"
WEEKS = (1, 20)
ROUNDS = 3
SEASON_START = date(2026, 8, 22)
COLUMNS = ("id", "name", "role", "positions", "age", "rating", "price", "out")


def extract(raw, codes, destination):
    """Reduce a saved FPL bootstrap-static response to ages, without birth dates."""

    def age(born):
        born = date.fromisoformat(born)
        early = (SEASON_START.month, SEASON_START.day) < (born.month, born.day)
        return SEASON_START.year - born.year - early

    players = {str(p["code"]): p["birth_date"] for p in raw["elements"]}
    with destination.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["code", "age"])
        for code in codes:
            writer.writerow([code, age(players[code]) if players[code] else ""])


def ages():
    """Whole years at the start of the season. Unlisted ages are None."""
    with AGES.open(newline="") as f:
        return {
            f"P{r['code']}": int(r["age"]) if r["age"] else None
            for r in csv.DictReader(f)
        }


def ages_id():
    return sha256(AGES.read_bytes()).hexdigest()


def senior(player):
    """Players under 22 don't take one of the 25 squad places."""
    return player.get("age") is None or player["age"] >= MARKET["senior"]


def seniors(squad):
    return sum(map(senior, squad.values()))


def value(player):
    """What a player is worth to a club that doesn't rely on them."""
    age = player["age"] if player.get("age") is not None else MARKET["peak"]
    return (
        MARKET["base"]
        * MARKET["growth"] ** (player["rating"] - 80)
        * MARKET["decline"] ** max(0, age - MARKET["peak"])
    )


def first_choice(squad):
    """The best-rated eleven in a 4-3-3."""
    eleven = set()
    for role, count in zip("GDMF", SHAPES["4-3-3"], strict=True):
        pool = [p for p in squad.values() if p["role"] == role]
        pool.sort(key=lambda p: (-p["rating"], p["id"]))
        eleven.update(p["id"] for p in pool[:count])
    return eleven


def strength(squad):
    eleven = first_choice(squad)
    return sum(squad[i]["rating"] for i in eleven) / max(1, len(eleven))


def prices(squad):
    """Public asking prices. A club asks more for its first-choice players."""
    eleven = first_choice(squad)
    return {
        pid: max(1, round(value(p) * (MARKET["first_choice"] if pid in eleven else 1)))
        for pid, p in squad.items()
    }


def halfway(low, high):
    return ceil((low + high) / 2)


class Window:
    """One transfer window. `managed` is False when the club sits it out.

    The window holds the league's live squads and budgets. A round settles
    every club's requests together, then rivals pick their next targets.
    """

    def __init__(self, league, managed=True):
        self.league = league
        self.squads = league.squads
        self.club = league.club
        self.managed = managed
        self.entered = False
        self.closed = False
        self.round = 1
        self.sold = Counter()
        self.homes = {pid: c for c, squad in self.squads.items() for pid in squad}
        self.ended = set()  # (buyer, player) pairs whose talks are over
        self.offers = {}  # rival offers for the managed club's players
        self.requests = {}  # each rival's targets this round, best first
        self.results = []
        self.deals = []
        # Deals during the window don't change prices or club standings.
        self.prices = {
            pid: fee
            for squad in self.squads.values()
            for pid, fee in prices(squad).items()
        }
        self.elevens = {c: first_choice(squad) for c, squad in self.squads.items()}
        self.strengths = {c: strength(squad) for c, squad in self.squads.items()}
        self.plan_rivals()

    # Public view

    def available(self, pid, seller):
        return pid not in self.league.moved and self.sold[seller] < MARKET["sales"]

    def steps_down(self, pid, seller, buyer):
        """First-choice players refuse a much weaker club."""
        gap = self.strengths[seller] - self.strengths[buyer]
        return pid in self.elevens[seller] and gap >= MARKET["step_down"]

    def listing(self):
        """Players their clubs can sell now and are still willing to discuss."""
        clubs = {}
        for club, squad in self.squads.items():
            if club == self.club:
                continue
            rows = [
                [
                    p["id"],
                    p["name"],
                    p["role"],
                    "/".join(p.get("positions") or [p["role"]]),
                    p.get("age"),
                    p["rating"],
                    self.prices[p["id"]],
                    p["out"],
                ]
                for p in sorted(squad.values(), key=lambda p: (-p["rating"], p["id"]))
                if self.available(p["id"], club)
                and self.covered(club, p["id"])
                and (self.club, p["id"]) not in self.ended
            ]
            if rows:
                clubs[club] = rows
        return dict(columns=list(COLUMNS), clubs=clubs)

    def view(self):
        own = self.squads[self.club]
        state = dict(
            stage="trade" if self.entered else "enter",
            round=self.round,
            rounds=ROUNDS,
            sales_left=MARKET["sales"] - self.sold[self.club],
            seniors=seniors(own),
            senior_limit=self.league.limits[self.club],
            offers=[
                dict(
                    id=pid,
                    name=own[pid]["name"],
                    club=o["club"],
                    offer=o["offer"],
                    price=self.prices[pid],
                )
                for pid, o in self.offers.items()
            ],
            results=self.results,
            deals=self.deals,
        )
        if self.entered:
            state["market"] = self.listing()
        return state

    # Rival policy

    def budget(self, club):
        """Money a club can still spend. An open offer keeps its fee aside."""
        held = sum(o["offer"] for o in self.offers.values() if o["club"] == club)
        return self.league.budgets[club] - held

    def full(self, club):
        """No squad place is left. An open offer for a senior player keeps one."""
        held = sum(
            o["club"] == club and senior(self.squads[self.club][pid])
            for pid, o in self.offers.items()
        )
        return seniors(self.squads[club]) + held >= self.league.limits[club]

    def covered(self, club, pid):
        """A rival keeps one more player per line than its formation needs."""
        squad = self.squads[club]
        role = squad[pid]["role"]
        shape = COACHES[self.league.sc.coaches[club]][0]
        needed = SHAPES[shape]["GDMF".index(role)] + 1
        return sum(p["role"] == role for p in squad.values()) > needed

    def targets(self, club):
        """Affordable players who most improve a rival's line-up for the money.

        Rivals buy squad players anywhere, but first-choice players only from
        weaker clubs, and nobody past their early thirties.
        """
        squad = self.squads[club]
        budget = self.budget(club)
        full = self.full(club)
        shape = COACHES[self.league.sc.coaches[club]][0]
        weakest = {}
        for role, count in zip("GDMF", SHAPES[shape], strict=True):
            ratings = sorted(
                (p["rating"] for p in squad.values() if p["role"] == role), reverse=True
            )
            weakest[role] = ratings[count - 1] if len(ratings) >= count else 50
        found = []
        for seller, pool in self.squads.items():
            if seller == club or (seller == self.club and not self.managed):
                continue
            for pid, p in pool.items():
                gain = p["rating"] - weakest[p["role"]]
                fee = self.prices[pid]
                worth = gain - MARKET["thrift"] * fee / max(1, budget)
                if worth <= 0 or fee > budget or p["out"] or (full and senior(p)):
                    continue
                if not self.available(pid, seller) or (club, pid) in self.ended:
                    continue
                if (p.get("age") or 0) > MARKET["oldest"]:
                    continue
                gap = self.strengths[club] - self.strengths[seller]
                if pid in self.elevens[seller] and gap < MARKET["step_up"]:
                    continue
                if seller != self.club and not self.covered(seller, pid):
                    continue
                found.append((worth, p["rating"], pid, seller, fee))
        found.sort(reverse=True)
        return [row[2:] for row in found[: MARKET["shortlist"]]]

    def ceiling(self, club, pid, fee):
        """The most a rival will pay for one of the managed club's players."""
        rng = Random(
            f"{self.league.sc.setup_seed}:ceiling:{self.league.week}:{club}:{pid}"
        )
        most = max(1, round(fee * rng.uniform(*MARKET["ceiling"])))
        return min(most, self.league.budgets[club])

    def plan_rivals(self):
        """List every rival's targets from the same squads and budgets.

        Rivals ask each other directly. A rival makes the managed club one
        offer at a time, for a player near the top of its list.
        """
        busy = {o["club"] for o in self.offers.values()}
        self.requests = {}
        approaches = {}
        for club in self.squads:
            if club == self.club:
                continue
            found = self.targets(club)
            self.requests[club] = [(i, fee) for i, c, fee in found if c != self.club]
            if club in busy:
                continue
            for pid, seller, fee in found[: MARKET["approach"]]:
                if seller == self.club and pid not in self.offers:
                    most = self.ceiling(club, pid, fee)
                    approaches.setdefault(pid, []).append((most, club))
                    break
        for pid, bids in sorted(approaches.items()):
            most, club = max(bids)
            self.offers[pid] = dict(
                club=club, offer=max(1, round(most * MARKET["opening"])), most=most
            )

    # Settlement

    def floor(self, pid):
        """The least a club takes, fixed for the whole window."""
        rng = Random(f"{self.league.sc.setup_seed}:floor:{self.league.week}:{pid}")
        return max(1, ceil(self.prices[pid] * rng.uniform(*MARKET["floor"])))

    def owner(self, pid):
        return next(c for c, squad in self.squads.items() if pid in squad)

    def move(self, pid, seller, buyer, fee):
        player = self.squads[seller].pop(pid)
        self.squads[buyer][pid] = player
        self.league.budgets[seller] += fee
        self.league.budgets[buyer] -= fee
        self.league.moved.add(pid)
        self.sold[seller] += 1
        if buyer == self.club:
            self.league.minutes.setdefault(pid, 0)
            self.league.starts.setdefault(pid, 0)
        deal = dict(
            week=self.league.week,
            round=self.round,
            club=buyer,
            seller=seller,
            id=pid,
            name=player["name"],
            role=player["role"],
            rating=player["rating"],
            fee=fee,
        )
        self.league.signings.append(deal)
        self.deals.append(
            {k: deal[k] for k in ("round", "name", "seller", "club", "fee")}
        )

    def report(self, kind, pid, name, club, outcome, **extra):
        self.results.append(
            dict(kind=kind, id=pid, name=name, club=club, outcome=outcome, **extra)
        )

    def answer_offers(self, answers):
        """The managed club's sales settle first, so their money can be spent."""
        open_offers = self.offers
        self.offers = {}
        answered = {a["id"]: a for a in answers}
        for pid in [*answered, *(i for i in open_offers if i not in answered)]:
            offer = open_offers[pid]
            club = offer["club"]
            name = self.squads[self.club][pid]["name"]
            answer = answered.get(pid)
            if answer is None:
                self.ended.add((club, pid))
                self.report("sell", pid, name, club, "No answer, so the offer lapsed.")
                continue
            ask = answer.get("ask", offer["offer"])
            if ask > offer["most"] * (1 + MARKET["patience"]):
                self.ended.add((club, pid))
                self.report(
                    "sell", pid, name, club, "Asked far too much. Talks are over."
                )
            elif self.sold[self.club] >= MARKET["sales"]:
                self.ended.add((club, pid))
                self.report(
                    "sell", pid, name, club, "You have already sold two players."
                )
            elif ask <= min(offer["most"], self.league.budgets[club]):
                self.report("sell", pid, name, club, "Sold.", fee=ask)
                self.move(pid, self.club, club, ask)
            else:
                most = min(offer["most"], self.league.budgets[club])
                raised = halfway(offer["offer"], most)
                self.offers[pid] = dict(offer, offer=raised, most=most)
                self.report("sell", pid, name, club, "Asked too much.", counter=raised)

    def fee(self, buyer, pid, bid):
        """The agreed fee, or None after reporting which check failed."""
        league = self.league
        seller = self.owner(pid)
        reason = extra = None
        asked = self.prices[pid]
        offered, bid = bid, min(bid, asked)
        if pid in league.moved:
            reason = f"Joined {seller} instead."
        elif bid > self.budget(buyer):
            reason = f"Not enough money. £{league.budgets[buyer]}m is left."
        elif senior(self.squads[seller][pid]) and self.full(buyer):
            reason = (
                f"No squad place. Your limit is {league.limits[buyer]} "
                f"players aged {MARKET['senior']} or over."
            )
        elif self.sold[seller] >= MARKET["sales"]:
            reason = "The club has already sold two players in this window."
        elif not self.covered(seller, pid):
            reason = "The club has too little cover to sell."
        elif bid < (floor := self.floor(pid)):
            if bid >= floor * (1 - MARKET["patience"]):
                reason = "Bid too low."
                extra = dict(counter=halfway(floor, asked))
            else:
                reason = "Bid far too low. Talks are over for this window."
                self.ended.add((buyer, pid))
        elif self.steps_down(pid, seller, buyer):
            reason = "The player won't join a much weaker club."
            self.ended.add((buyer, pid))
        if reason is None:
            return bid
        if buyer == self.club:
            name = self.squads[seller][pid]["name"]
            self.report(
                "buy", pid, name, self.homes[pid], reason, bid=offered, **(extra or {})
            )
        return None

    def preference(self, pid, ranks):
        """Players prefer the club where fewer teammates in their line are better."""
        player = self.squads[self.owner(pid)][pid]

        def key(club):
            squad = self.squads[club]
            ahead = sum(
                p["role"] == player["role"] and p["rating"] >= player["rating"]
                for p in squad.values()
            )
            return ahead, ranks[club], -self.strengths[club], club

        return key

    def settle(self, bids):
        """Match buyers and players without giving any club priority.

        Each buyer proposes its next workable request. Every wanted player
        picks one club, and a club at its sales limit keeps the best fees.
        Repeat until nobody has a request left.
        """
        queues = {c: list(r) for c, r in self.requests.items()}
        queues[self.club] = list(bids)
        ranks = {r["club"]: r["rank"] for r in self.league.table()}
        while True:
            wanted = {}
            for club, queue in queues.items():
                while queue:
                    pid, bid = queue[0]
                    agreed = self.fee(club, pid, bid)
                    if agreed is not None:
                        wanted.setdefault(pid, {})[club] = agreed
                        break
                    queue.pop(0)
            if not wanted:
                return
            chosen = []
            for pid, clubs in wanted.items():
                winner = min(clubs, key=self.preference(pid, ranks))
                chosen.append((clubs[winner], pid, winner))
            for agreed, pid, winner in sorted(chosen, reverse=True):
                seller = self.owner(pid)
                # An earlier sale in this pass can use up the seller's limit
                # or cover. The buyer keeps its request for the next pass.
                if self.sold[seller] >= MARKET["sales"] or not self.covered(
                    seller, pid
                ):
                    continue
                name = self.squads[seller][pid]["name"]
                for club in wanted[pid]:
                    _, offered = queues[club].pop(0)
                    if club == self.club != winner:
                        self.report(
                            "buy",
                            pid,
                            name,
                            seller,
                            f"Chose {winner} instead.",
                            bid=offered,
                        )
                if winner == self.club:
                    self.report("buy", pid, name, seller, "Signed.", fee=agreed)
                self.move(pid, seller, winner, agreed)

    # Decisions

    def validate(self, action):
        week = self.league.week
        if not self.entered:
            fields(action, ["week", "enter"], [])
            require(type(action["enter"]) is bool, "Set enter to true or false")
        else:
            fields(action, ["week", "round"], ["buy", "sell", "done"])
            require(action["round"] == self.round, "Wrong round")
            require(
                type(action.get("done", False)) is bool, "Set done to true or false"
            )
            self.validate_deals(action.get("buy", []), action.get("sell", []))
            require(
                action.get("buy") or action.get("sell") or action.get("done"),
                'Send at least one buy or sell, or "done": true to close the window',
            )
        require(type(action["week"]) is int and action["week"] == week, "Wrong week")

    def validate_deals(self, buy, sell):
        for deals in (buy, sell):
            require(
                type(deals) is list and all(type(d) is dict for d in deals),
                "buy and sell must be lists of objects",
            )
            ids = [d.get("id") for d in deals]
            require(
                all(type(i) is str for i in ids) and len(set(ids)) == len(ids),
                "Name each player once by id",
            )
        others = {
            i for c, squad in self.squads.items() if c != self.club for i in squad
        }
        for deal in buy:
            fields(deal, ["id", "bid"], [])
            require(deal["id"] in others, "Buy only players from the market list")
            require(
                (self.club, deal["id"]) not in self.ended,
                "Talks for this player are over until the next window",
            )
            require(
                type(deal["bid"]) is int and deal["bid"] > 0,
                "Each bid must be a positive whole number of £m",
            )
        for deal in sell:
            require(deal["id"] in self.offers, "Sell only players with a current offer")
            require(
                deal.keys() == {"id", "accept"}
                and deal["accept"] is True
                or deal.keys() == {"id", "ask"}
                and type(deal["ask"]) is int
                and deal["ask"] > 0,
                'Answer an offer with "accept": true or a whole-number "ask" in £m',
            )

    def submit(self, action):
        require(not self.closed, "The window is closed")
        self.validate(action)
        if not self.entered:
            if action["enter"]:
                self.entered = True
            else:
                self.finish()
            return
        self.play_round(action.get("buy", []), action.get("sell", []))
        if action.get("done"):
            self.finish()

    def play_round(self, buy=(), sell=()):
        self.results = []
        self.answer_offers(sell)
        self.settle([(d["id"], d["bid"]) for d in buy])
        self.round += 1
        if self.round > ROUNDS:
            self.close()
        else:
            self.plan_rivals()

    def finish(self):
        """Close to the manager. Rivals still trade in the remaining rounds."""
        results = self.results
        self.managed = False
        self.offers = {}
        while not self.closed:
            self.plan_rivals()
            self.play_round()
        self.results = results

    def close(self):
        self.offers = {}
        self.requests = {}
        self.closed = True
        for club in self.squads:
            self.league.cover(club)


if __name__ == "__main__":
    import json
    import sys

    from .rosters import SOURCE

    with SOURCE.open(newline="", encoding="utf-8") as f:
        roster = [r["code"] for r in csv.DictReader(f)]
    extract(json.loads(Path(sys.argv[1]).read_text()), roster, Path(sys.argv[2]))
