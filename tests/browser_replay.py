"""Optional UI check. Run with uv run --with playwright python -m tests.browser_replay.

Install the browser once with uv run --with playwright playwright install chromium.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from prem.league import Scenario
from prem.model import Model, fake_client
from prem.runner import run as run_season
from prem.viewer import data, render

UNSAFE = '<img src=x onerror="alert(1)">'


def client(body):
    """Reject one answer, then write HTML everywhere an agent can write text."""
    reply = fake_client(body)
    message = reply["choices"][0]["message"]
    message["reasoning"] = f"Full reasoning {UNSAFE}"
    state = json.loads(body["messages"][-1]["content"])
    if state["observation"]["phase"] == "prematch":
        if not state.get("notebook_results"):
            entry = dict(op="append", text=f"Notebook {UNSAFE}")
            message["content"] = json.dumps(dict(notebook=entry))
        elif not state["correction"]:
            message["content"] = json.dumps(dict(action={}, reason=UNSAFE))
    if "notebook" not in json.loads(message["content"]):
        answer = json.loads(message["content"])
        message["content"] = json.dumps(answer | dict(reason=f"Short reason {UNSAFE}"))
    return reply


def check(page, root):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(4000)

    def healthy():
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def open_replay(folder, place=""):
        page.goto("about:blank")
        page.goto(render(root / folder).as_uri() + place)
        page.wait_for_selector("h1", state="attached")
        healthy()

    def follow(name):
        page.get_by_role("link", name=name, exact=True).last.click()
        healthy()

    scored = data(root / "paired")
    weeks = scored["run"]["weeks"]
    agent = run_season(
        Scenario(club="CHE", roster="2026-27", preset="smoke"),
        "fake",
        Model(client=client),
        root,
    )["run"]

    def press(name):
        page.get_by_role("button", name=name, exact=True).first.click()
        healthy()

    def seek(minute):
        slider = page.get_by_role("slider", name="Match minute")
        slider.fill(str(minute))
        assert slider.input_value() == str(minute)
        healthy()

    for width in (390, 1200):
        page.set_viewport_size({"width": width, "height": 860})
        page.emulate_media(color_scheme="dark")
        open_replay("paired")
        scheme = "getComputedStyle(document.documentElement).colorScheme"
        assert page.evaluate(scheme) == "light"
        press("Dark mode")
        page.reload()
        page.wait_for_selector(".week-summary")
        assert page.evaluate(scheme) == "dark"
        press("Light mode")
        assert page.evaluate(scheme) == "light"
        mine, base = weeks[-1]["row"]["pts"], scored["baseline"][-1]["pts"]
        assert f"{mine} pts" in page.locator(".rank").inner_text()
        assert "baseline" in page.locator(".finish").inner_text()
        assert page.locator(".strips button").count() == len(weeks) == 38
        assert page.locator(".tbl .us td").last.inner_text() == str(mine)
        press("Points")
        assert page.locator(".graph polyline").count() == 2
        press("Previous week")
        assert "Matchweek 37" in page.locator(".weekbtn").inner_text()
        page.locator(".strips button").first.click()
        assert "0–4" in page.locator(".week-summary .scorebox").inner_text()
        assert page.locator(".scorer").count() == 4
        page.locator(".scorer").first.click()
        assert page.locator(".seek").input_value() == "38"
        assert "Goal!" in page.locator(".ticker").inner_text()
        page.go_back()
        page.wait_for_selector(".week-summary")
        press("All 20")
        assert page.locator(".tbl tbody tr").count() == 20
        press("Back")
        page.wait_for_selector(".strips")
        press("Run details")
        assert f"{base} for the baseline" in page.locator("main").inner_text()
        press("Fixtures")
        press("Won")
        assert set(page.locator("#matches .result").all_text_contents()) == {"W"}
        press("All")
        page.locator("#matches .fixtureRow").nth(37).click()
        assert page.url.endswith("#match-38")
        press("All decisions")
        assert page.locator(".decisionrow").count() == len(weeks[-1]["decisions"]) + 1
        seek(91)
        game = weeks[-1]["game"]
        final = game["score"] if game["home"] == "FUL" else game["score"][::-1]
        assert "–".join(map(str, final)) in page.locator(".booth h2").first.inner_text()
        page.go_back()
        page.wait_for_selector("#matches")
        assert page.evaluate("scrollY") > 0, "Back should return to the same match row"

        # The first fixture is away. Shots and scores follow the managed club.
        open_replay("paired", "#match-1")
        assert page.locator(".ticker button").count() == 1
        page.get_by_label("Playback speed").select_option("4")
        press("Play match")
        press("Dark mode")
        page.wait_for_selector(".ticker .info-shot")
        press("Pause playback")
        press("Light mode")
        assert "saves" in page.locator(".ticker").inner_text()
        press("Next decision")
        assert page.locator(".seek").input_value() == "34"
        press("What happened next")
        assert "Goal!" in page.locator(".detail").inner_text()
        seek(38)
        assert "0–1" in page.locator(".scorebox").inner_text()
        assert page.locator(".goalpin").count() == 1
        press("Full log")
        page.locator(".booth .info-shot").first.click()
        assert page.locator(".seek").input_value() == "31"
        assert not page.locator(".goalpin, .info-goal").count()
        assert "0–0" in page.locator(".scorebox").inner_text()
        page.keyboard.press("ArrowLeft")
        assert page.locator(".seek").input_value() == "0"
        press("Next match")
        assert page.url.endswith("#match-2")
        press("Previous match")
        assert page.url.endswith("#match-1")

        # Every transfer decision appears, including several rounds at minute zero.
        open_replay(agent, "#transfers")
        assert "Before match 1" in page.locator(".window").first.text_content()
        assert page.locator(".deal").count()
        follow("See its decisions")
        page.wait_for_selector(".decision")
        assert "Entered the transfer market" in page.locator(".decision").inner_text()
        press("What it saw")
        assert "Transfer budget" in page.locator(".detail").inner_text()
        press("Next decision")
        bids = page.locator(".decision").inner_text()
        assert "asking price" in bids and "accepted £" in bids
        press("All decisions")
        page.locator(".decisionrow").get_by_text("KO", exact=True).click()
        kickoff = page.locator(".decision")
        for words in ("Short reason", "Notebook", "Its first answer was rejected"):
            assert words in kickoff.text_content(), kickoff.text_content()
        for name, words in {
            "Full reasoning": "Full reasoning",
            "What it saw": "What scouts expect",
            "Lineup": "fitness in percent",
            "Notebook": UNSAFE,
            "Raw data": "Exact input",
        }.items():
            press(name)
            assert words in kickoff.locator(".detail").text_content(), name
            if name == "Lineup":
                assert kickoff.locator(".man").count() == 11
        assert not page.locator("img").count()
        assert page.locator(".marker").count() == 11
        assert all("%" in x for x in page.locator(".marker").all_text_contents())
        press("Squad")
        assert page.locator(".roster tbody tr").count() >= 11
        press("Season")
        assert "Short reason" not in page.locator("main").inner_text()
        assert not page.locator("img").count()
        press("Replay season")
        press("Pause playback")
        assert "Transfer window" in page.locator(".scorebox").inner_text()

        # Continuing from the last minute advances to the next fixture in season mode.
        seek(90)
        page.get_by_label("Playback speed").select_option("4")
        press("Play match")
        page.wait_for_url("**#match-2")
        press("Pause playback")
        assert page.get_by_label("Matchweek").input_value() == "1"

        # Saved situations begin at the model's decision, with a playable finish.
        open_replay("touchline")
        assert page.locator("a.case").count() == 3
        for i in range(3):
            page.locator("a.case").nth(i).click()
            page.wait_for_selector(".decision")
            healthy()
            seek(91)
            follow("← All situations")
            page.wait_for_selector("a.case")


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        with ZipFile("results/examples/example.zip") as archive:
            archive.extractall(temp)
        browser = pw.chromium.launch()
        check(browser.new_page(), Path(temp))
        browser.close()
