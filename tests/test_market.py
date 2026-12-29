"""Transfer windows between the 20 real clubs."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from prem.brief import DOCS
from prem.codex import schema
from prem.config import BUDGETS, MARKET
from prem.football import Invalid
from prem.league import SHOP, League, Scenario
from prem.market import ages, seniors
from prem.model import Model, fake_client
from prem.numbers import SquadNumbers
from prem.reference import reference
from prem.runner import commit, encode, lines, manifest, replay, run

# Fees reported for summer 2026 moves between Premier League clubs, in £m, with
# each player's FC 27 rating and age. Sources are in prem/data/README.md.
DEALS = """Enzo 86 25 124.7,Rogers 84 24 118.7,Anderson 84 23 116.1,Tonali 85 26 92.9,
Bruno 86 28 75,Savio 80 22 75.4,Baleba 80 22 65.3,Ndiaye 82 26 60.2,Lacroix 82 26 52.2,
vanHecke 81 26 51.6,Konsa 84 28 51.3,Jackson 79 25 47.7,Andrey 80 22 48.4,NicoG 81 24 48.2,
Delap 77 23 45.1,Vuskovic 81 19 46.4,Trafford 79 23 40.2,Tielemans 85 29 35.3,
Johnson 78 25 22.2,McNeil 76 26 22.2,Munoz 82 30 22.1,Rushworth 76 25 22.1,Struijk 76 27 20,
George 72 20 18.1,Tosin 77 28 10,Awoniyi 74 29 9,Lukic 78 30 9,Diop 75 29 8.6,
EMartinez 85 33 7.5,Norgaard 79 32 7.1,Onyeka 75 28 6,Gelhardt 73 24 6.5,Welbeck 80 35 5,
Pinnock 75 33 5,Iroegbunam 76 23 13"""


def scenario(**settings):
    return Scenario(**dict(club="CHE", roster="2026-27") | settings)


def entered(**settings):
    league = League(scenario(**settings))
    league.submit_window(dict(week=1, enter=True))
    return league


def rows(league):
    """The market list as one dict per player."""
    market = league.observe()["window"]["market"]
    return [
        dict(zip(market["columns"], row, strict=True), club=club)
        for club, players in market["clubs"].items()
        for row in players
    ]


def buy(league, pid, bid, **extra):
    """Bid while no rival is asking for anyone, so only the bid decides."""
    league.window.requests = {}
    action = dict(week=1, round=league.window.round, buy=[dict(id=pid, bid=bid)])
    league.submit_window(action | extra)
    return next(r for r in league.window.results if r["id"] == pid)


def willing(league):
    """A player who will join and whose club can spare them."""
    window = league.window
    return next(
        p
        for p in rows(league)
        if 20 <= p["price"] <= 60
        and window.covered(p["club"], p["id"])
        and not window.steps_down(p["id"], p["club"], league.club)
    )


class WindowTests(unittest.TestCase):
    def test_prices_resemble_real_fees(self):
        ratios = []
        for deal in DEALS.replace("\n", "").split(","):
            _, rating, age, fee = deal.split()
            worth = (
                MARKET["base"]
                * MARKET["growth"] ** (int(rating) - 80)
                * MARKET["decline"] ** max(0, int(age) - MARKET["peak"])
            )
            # Asking prices run from the plain value to the first-choice premium.
            ratios.append(worth * (1 + MARKET["first_choice"]) / 2 / float(fee))
        self.assertEqual(len(ratios), 35)
        self.assertGreaterEqual(sum(1 / 2 <= r <= 2 for r in ratios), 30)
        self.assertTrue(0.8 <= sorted(ratios)[17] <= 1.25)

    def test_ages_cover_the_roster(self):
        league = League(scenario())
        players = {i for squad in league.squads.values() for i in squad}
        known = ages()
        self.assertEqual(known.keys(), {i for i in players if i.startswith("P")})
        self.assertTrue(all(a is None or 15 <= a <= 45 for a in known.values()))

    def test_budgets_and_first_question(self):
        league = League(scenario())
        self.assertEqual(league.budgets, BUDGETS | {"CHE": 100})
        self.assertEqual(League(scenario(club="IPS")).budgets["IPS"], 100)
        obs = league.observe()
        self.assertEqual((obs["phase"], obs["window"]["stage"]), ("window", "enter"))
        self.assertNotIn("market", obs["window"])
        for bad in (
            {},
            dict(week=1),
            dict(week=2, enter=True),
            dict(week=1, enter=1),
            dict(week=1, enter="yes"),
            dict(week=1, round=1, done=True),
        ):
            with self.subTest(bad), self.assertRaises(Invalid):
                league.submit_window(bad)
        with self.assertRaises(Invalid):
            league.submit_matchweek({})
        squad = deepcopy(league.squads["CHE"])
        obs = league.submit_window(dict(week=1, enter=False))
        self.assertEqual(obs["phase"], "prematch")
        self.assertEqual(league.squads["CHE"], squad)
        self.assertEqual(league.budgets["CHE"], 100)
        self.assertGreater(len(league.signings), 10)

    def test_bids_meet_a_secret_lowest_price(self):
        league = entered()
        target = willing(league)
        floor = league.window.floor(target["id"])
        self.assertTrue(0.8 * target["price"] <= floor <= target["price"])
        self.assertNotIn("floor", encode(league.observe()))

        def bid(amount):
            trial = deepcopy(league)
            return trial, buy(trial, target["id"], amount)

        after, result = bid(floor)
        self.assertEqual((result["outcome"], result["fee"]), ("Signed.", floor))
        self.assertIn(target["id"], after.squads["CHE"])
        self.assertEqual(after.budgets["CHE"], 100 - floor)
        _, result = bid(target["price"] + 30)
        self.assertEqual(result["fee"], target["price"])
        after, result = bid(floor - 1)
        self.assertNotIn(target["id"], after.squads["CHE"])
        self.assertTrue(floor <= result["counter"] <= target["price"])
        self.assertEqual(
            buy(after, target["id"], result["counter"])["fee"], result["counter"]
        )
        after, result = bid(1)
        self.assertIn("Talks are over", result["outcome"])
        self.assertNotIn(target["id"], [p["id"] for p in rows(after)])
        with self.assertRaises(Invalid):
            buy(after, target["id"], target["price"])

    def test_refusals_explain_themselves(self):
        league = entered(club="IPS")
        star = max(rows(league), key=lambda p: (p["rating"], -p["price"]))
        league.budgets["IPS"] = 500
        league.limits["IPS"] = 50
        self.assertIn("weaker club", buy(league, star["id"], star["price"])["outcome"])
        league = entered()
        league.budgets["CHE"] = 5
        target = willing(league)
        outcome = buy(league, target["id"], target["price"])["outcome"]
        self.assertIn("Not enough money", outcome)
        league = entered()
        league.limits["CHE"] = seniors(league.squads["CHE"])
        target = next(
            p for p in rows(league) if (p["age"] or 30) >= 22 and p["price"] < 90
        )
        self.assertIn(
            "No squad place", buy(league, target["id"], target["price"])["outcome"]
        )

    def test_the_list_offers_only_players_clubs_can_spare(self):
        league = entered()
        listed = {p["id"]: p["club"] for p in rows(league)}
        self.assertGreater(len(listed), 300)
        short = [
            i
            for club, squad in league.squads.items()
            for i in squad
            if club != "CHE" and not league.window.covered(club, i)
        ]
        self.assertTrue(short)
        self.assertTrue(listed.keys().isdisjoint(short))

    def test_selling(self):
        league = entered()
        offers = league.window.offers
        pid, offer = next((i, o) for i, o in offers.items() if o["most"] > o["offer"])
        self.assertNotIn("most", encode(league.observe()["window"]["offers"]))
        most = offer["most"]

        def answer(**reply):
            trial = deepcopy(league)
            trial.submit_window(dict(week=1, round=1, sell=[dict(id=pid, **reply)]))
            result = next(r for r in trial.window.results if r["id"] == pid)
            return trial, result

        after, result = answer(accept=True)
        self.assertEqual(result["fee"], offer["offer"])
        self.assertIn(pid, after.squads[offer["club"]])
        self.assertEqual(after.budgets["CHE"], 100 + offer["offer"])
        self.assertEqual(answer(ask=most)[1]["fee"], most)
        after, result = answer(ask=most + 1)
        self.assertTrue(offer["offer"] <= result["counter"] <= most)
        self.assertEqual(after.window.offers[pid]["offer"], result["counter"])
        after, result = answer(ask=most * 2)
        self.assertIn("Talks are over", result["outcome"])
        self.assertIn(pid, after.squads["CHE"])
        others = [i for i in league.squads["CHE"] if i not in offers]
        for sell in (
            [dict(id=others[0], accept=True)],
            [dict(id=pid)],
            [dict(id=pid, accept=False)],
            [dict(id=pid, accept=True, ask=5)],
            [dict(id=pid, ask=2.5)],
            [dict(id=pid, accept=True)] * 2,
        ):
            with self.subTest(sell), self.assertRaises(Invalid):
                league.submit_window(dict(week=1, round=1, sell=sell))

    def test_rivals_keep_the_money_for_an_open_offer(self):
        checked = 0
        for club in ("AVL", "CHE", "FUL", "LIV", "MCI", "TOT"):
            league = entered(club=club)
            if not league.window.offers:
                continue
            sell = [
                dict(id=i, ask=o["most"] + 1) for i, o in league.window.offers.items()
            ]
            for rival in {o["club"] for o in league.window.offers.values()}:
                # Only the offer uses this money, so any other signing breaks it.
                league.budgets[rival] = max(
                    o["most"]
                    for o in league.window.offers.values()
                    if o["club"] == rival
                )
            league.submit_window(dict(week=1, round=1, sell=sell))
            offers = dict(league.window.offers)
            answers = [dict(id=i, accept=True) for i in offers]
            if not answers:
                continue
            league.submit_window(dict(week=1, round=2, sell=answers))
            fees = {r["id"]: r.get("fee") for r in league.window.results}
            for pid, offer in offers.items():
                checked += 1
                self.assertEqual(fees[pid], offer["offer"])
        self.assertGreater(checked, 5)

    def test_results_show_the_bid_the_manager_made(self):
        league = entered(club="LIV")
        target = next(p for p in rows(league) if p["name"] == "Bruno Fernandes")
        for bid in (target["price"] - 1, target["price"] + 5):
            trial = deepcopy(league)
            buy = [dict(id=target["id"], bid=bid)]
            trial.submit_window(dict(week=1, round=1, buy=buy))
            result = next(r for r in trial.window.results if r["kind"] == "buy")
            self.assertRegex(result["outcome"], "^Chose [A-Z]{3} instead")
            self.assertEqual(result["bid"], bid)

    def test_a_youth_keeper_replaces_the_last_one_sold(self):
        league = entered(club="BHA", preset="thin")
        squad = league.squads["BHA"]
        keeper = next(i for i, p in squad.items() if p["role"] == "G")
        league.window.move(keeper, "BHA", "ARS", 1)
        obs = league.submit_window(dict(week=1, round=1, done=True))
        youth = next(p for p in obs["squad"] if p["role"] == "G")
        self.assertTrue(youth["generated"])
        self.assertEqual(
            youth["attributes"].keys(),
            league.squads["ARS"][keeper]["attributes"].keys(),
        )
        while league.week == 1:
            obs = commit(league, obs, reference(obs))
        self.assertEqual(league.week, 2)

    def test_a_club_can_accept_every_offer(self):
        league = entered()
        offers = {
            pid: dict(club=club, offer=5, most=5)
            for pid, club in zip(
                league.squads["CHE"], ("ARS", "FUL", "LIV", "MCI"), strict=False
            )
        }
        league.window.offers = dict(offers)
        sell = [dict(id=i, accept=True) for i in offers]
        league.submit_window(dict(week=1, round=1, sell=sell))
        self.assertTrue(offers.keys().isdisjoint(league.squads["CHE"]))
        self.assertEqual(league.budgets["CHE"], 120)

    def test_sale_money_can_be_spent_in_the_same_round(self):
        league = entered()
        pid, offer = next(iter(league.window.offers.items()))
        target = willing(league)
        league.budgets["CHE"] = target["price"] - offer["offer"]
        league.window.requests = {}
        league.submit_window(
            dict(
                week=1,
                round=1,
                sell=[dict(id=pid, accept=True)],
                buy=[dict(id=target["id"], bid=target["price"])],
            )
        )
        self.assertIn(target["id"], league.squads["CHE"])
        self.assertEqual(league.budgets["CHE"], 0)

    def test_window_ends_after_three_rounds_or_when_done(self):
        league = entered()
        for i in (1, 2, 3):
            self.assertTrue(league.deciding)
            buy(league, rows(league)[i]["id"], 1)
        self.assertFalse(league.deciding)
        results = league.observe()["window"]["results"]
        self.assertEqual([r["kind"] for r in results].count("buy"), 1)
        league = entered()
        league.submit_window(dict(week=1, round=1, done=True))
        self.assertEqual(league.observe()["phase"], "prematch")

    def test_a_season_of_trading_keeps_the_league_consistent(self):
        for club in ("CHE", "IPS"):
            with self.subTest(club):
                league = League(scenario(club=club))
                money = sum(league.budgets.values())
                start = {i for squad in league.squads.values() for i in squad}
                obs = league.observe()
                while not league.done:
                    obs = commit(league, obs, reference(obs))
                self.assertEqual(sum(league.budgets.values()), money)
                self.assertGreaterEqual(min(league.budgets.values()), 0)
                homes = [i for squad in league.squads.values() for i in squad]
                self.assertEqual(len(homes), len(set(homes)))
                self.assertLessEqual(start, set(homes))
                moved = [s["id"] for s in league.signings]
                self.assertEqual(len(moved), len(set(moved)))
                self.assertEqual({s["week"] for s in league.signings}, {1, 20})
                for c, squad in league.squads.items():
                    self.assertLessEqual(seniors(squad), league.limits[c])

    def test_club_order_gives_no_advantage(self):
        league = League(scenario())
        shuffled = deepcopy(league)
        for each in (shuffled, shuffled.window.league):
            each.squads = dict(reversed(each.squads.items()))
        shuffled.window.squads = shuffled.squads
        for each in (league, shuffled):
            each.window.plan_rivals()
            each.submit_window(dict(week=1, enter=False))

        def deals(played):
            return {(s["id"], s["club"], s["fee"]) for s in played.signings}

        self.assertEqual(deals(league), deals(shuffled))

    def test_numbers_and_schema(self):
        league = entered()
        numbers = SquadNumbers()
        view = numbers.observe(league.observe())
        self.assertNotRegex(encode(view), r"P\d{4,}")
        target = willing(league)
        offer = view["window"]["offers"][0]
        listed = next(
            row[0]
            for row in view["window"]["market"]["clubs"][target["club"]]
            if row[1] == target["name"]
        )
        self.assertRegex(listed, r"^m\d+$")
        action = dict(
            week=1,
            round=1,
            buy=[dict(id=listed, bid=target["price"])],
            sell=[dict(id=offer["id"], accept=True)],
            done=True,
        )
        rule = schema(view)["properties"]["action"]
        text = json.dumps(rule)
        for field in action:
            self.assertIn(f'"{field}"', text)
        for bad in (offer["id"], target["id"], "m9999", None):
            with self.subTest(bad), self.assertRaises(Invalid):
                numbers.decode(dict(action, buy=[dict(id=bad, bid=1)]))
        league.window.requests = {}
        league.submit_window(numbers.decode(action))
        after = numbers.observe(league.observe())
        signed = next(p for p in after["squad"] if p["name"] == target["name"])
        self.assertEqual(signed["id"], str(len(view["squad"]) + 1))
        self.assertNotIn(offer["id"], [p["id"] for p in after["squad"]])
        # A player who left appears as an opponent in later match events.
        pid = numbers.players[offer["id"]]
        self.assertRegex(numbers.encode(dict(player=pid))["player"], r"^opp\d+$")

    def test_guide_examples_are_legal(self):
        text = (DOCS / "TRANSFERS.md").read_text()
        enter, trade = [
            json.loads(line) for line in text.splitlines() if line.startswith("{")
        ]
        league = League(scenario())
        league.submit_window(enter)
        league.window.offers = {"7": {}, "19": {}}
        other = next(iter(league.squads["ARS"]))
        trade["buy"][0]["id"] = other
        league.window.validate(trade)


class RunTests(unittest.TestCase):
    def test_traded_season_replays_and_shows_only_public_numbers(self):
        sent = []

        def client(body):
            sent.append(body["messages"][-1]["content"])
            return fake_client(body)

        with TemporaryDirectory() as temp:
            result = run(scenario(), "model", Model(client=client), temp)
            path = Path(temp) / result["run"]
            self.assertEqual((result["complete"], result["invalid"]), (True, 0))
            weeks = {
                row["week"]
                for row in lines(path / "decisions.jsonl")
                if row["observation"]["phase"] == "window"
            }
            self.assertEqual(weeks, {1, 20})
            self.assertEqual(replay(path).signings, result["signings"])
        for text in sent:
            self.assertNotRegex(text, r"\"P\d{4,}\"|floor|\"most\"")

    def test_replay_and_resume_after_selling_a_player(self):
        """Match reports name a sold player the same way in every rebuild."""

        def client(stop):
            def reply(body):
                state = json.loads(body["messages"][-1]["content"])
                obs = state["observation"]
                answer = fake_client(body)
                if obs["phase"] == "window" and obs["window"]["stage"] == "trade":
                    sell = [dict(id=obs["window"]["offers"][0]["id"], accept=True)]
                    choice = dict(action=dict(week=1, round=1, sell=sell, done=True))
                elif obs["phase"] != "prematch" or obs["week"] != 2:
                    return answer
                elif not state.get("notebook_results"):
                    choice = dict(notebook=dict(op="report", week=1))
                elif stop:
                    raise TimeoutError("Stopped after reading the report")
                else:
                    return answer
                answer["choices"][0]["message"]["content"] = json.dumps(choice)
                return answer

            return reply

        sc = scenario(club="FUL", preset="smoke")
        for stop in (False, True):
            with self.subTest(stop=stop), TemporaryDirectory() as temp:
                result = run(sc, "fake", Model(client=client(stop)), temp)
                self.assertEqual(result["complete"], not stop)
                if stop:
                    result = run(
                        sc, "fake", Model(client=fake_client), temp, resume=True
                    )
                self.assertTrue(result["complete"])
                self.assertIn("FUL", [s["seller"] for s in result["signings"]])
                self.assertTrue(replay(Path(temp) / result["run"]).done)

    def test_generated_shop_runs_still_replay(self):
        old = scenario(market=SHOP, preset="smoke")
        self.assertEqual((old.budget, old.windows), (45, ()))
        self.assertNotIn("market", manifest(old, "adaptive", {}))
        with TemporaryDirectory() as temp:
            result = run(old, "strongest", root=temp)
            league = replay(Path(temp) / result["run"])
        self.assertEqual(league.sc.market, SHOP)
        self.assertTrue(league.done)

    def test_only_the_2026_27_league_trades(self):
        self.assertEqual(Scenario().market, SHOP)
        for control in ("prematch", "live"):
            league = League(scenario(control=control))
            self.assertFalse(league.deciding)
            self.assertFalse(
                any("CHE" in (s["club"], s["seller"]) for s in league.signings)
            )
            self.assertTrue(league.signings)
        with self.assertRaises(Invalid):
            Scenario(market=2)


if __name__ == "__main__":
    unittest.main()
