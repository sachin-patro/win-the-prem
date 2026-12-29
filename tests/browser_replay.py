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
        page.wait_for_selector("h1")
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
    for width in (390, 1200):
        page.set_viewport_size({"width": width, "height": 860})

        # A scored season: the score, both points lines and every match.
        open_replay("paired")
        mine, base = weeks[-1]["row"]["pts"], scored["baseline"][-1]["pts"]
        assert page.locator(".points b").text_content() == str(mine)
        assert f"who got {base} " in page.locator(".versus-base").text_content()
        assert page.locator(".chart polyline").count() == 2
        assert page.locator("#matches .row").count() == len(weeks) == 38
        page.get_by_role("button", name="Won").click()
        assert set(page.locator("#matches .result i").all_text_contents()) == {"W"}
        page.get_by_role("button", name="All").click()
        page.locator("#matches .row").nth(37).click()
        page.wait_for_selector(".story")
        assert page.url.endswith("#match-38")
        assert page.locator("article").count() == len(weeks[-1]["decisions"])
        final = "–".join(map(str, weeks[-1]["game"]["score"]))
        assert page.locator(".now").last.text_content() == final
        page.go_back()
        page.wait_for_selector("#matches")
        assert page.evaluate("scrollY") > 0, "Back should return to the same match row"
        open_replay("paired", "#match-2")
        page.keyboard.press("ArrowLeft")
        page.wait_for_url("**#match-1")

        # What the agent wrote is shown as text.
        open_replay(agent, "#match-1")
        window = page.locator("article").first
        assert "Entered the transfer market" in window.text_content()
        window.get_by_role("button", name="What it saw", exact=True).click()
        assert "Transfer budget" in window.locator(".panel").text_content()
        bids = page.locator("article").nth(1).text_content()
        assert "asking price" in bids and "accepted £" in bids
        open_replay(agent, "#transfers")
        assert "Before match 1" in page.locator(".window").text_content()
        assert page.locator(".deal").count()
        follow("See its decisions")
        page.wait_for_selector(".story")
        kickoff = page.locator("article").filter(has_text="Before kickoff").first
        text = kickoff.text_content()
        for words in ("Short reason", "Notebook", "Its first answer was rejected"):
            assert words in text, words
        for name, words in {
            "Full reasoning": "Full reasoning",
            "What it saw": "What scouts expect",
            "Lineup": "fitness in percent",
            "Notebook": UNSAFE,
            "Raw data": "Exact input",
        }.items():
            kickoff.get_by_role("button", name=name, exact=True).click()
            assert words in kickoff.locator(".panel").text_content(), name
            if name == "Lineup":
                assert kickoff.locator(".man").count() == 11
            healthy()
        assert not page.locator("img").count()

        # Saved match situations.
        open_replay("touchline")
        assert page.locator("a.row").count() == 3
        for i in range(3):
            page.locator("a.row").nth(i).click()
            page.wait_for_selector(".story")
            assert page.locator("article").count()
            healthy()
            follow("← All situations")
            page.wait_for_selector("a.row")


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        with ZipFile("results/example.zip") as archive:
            archive.extractall(temp)
        browser = pw.chromium.launch()
        check(browser.new_page(), Path(temp))
        browser.close()
