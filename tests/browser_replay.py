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
        gap = weeks[-1]["row"]["pts"] - scored["baseline"][-1]["pts"]
        shown = page.locator(".score").text_content().replace("−", "-")
        assert int(shown) == gap
        assert page.locator(".chart polyline").count() == 2
        assert page.locator("a.row").count() == len(weeks) == 38
        page.locator("a.row").nth(37).click()
        page.wait_for_selector(".step")
        assert page.url.endswith("#match-38/1")
        assert page.locator(".step").count() == len(weeks[-1]["decisions"])
        follow("Next")
        assert page.url.endswith("#match-38/2")
        page.go_back()
        page.go_back()
        page.wait_for_selector("a.row")
        assert page.evaluate("scrollY") > 0, "Back should return to the same match row"

        # Next continues into the following match.
        open_replay("paired", f"#match-1/{len(weeks[0]['decisions'])}")
        follow("Next")
        assert page.url.endswith("#match-2/1")
        page.keyboard.press("ArrowLeft")
        page.wait_for_url("**#match-1/*")

        # What the agent wrote is searchable, and shown as text.
        open_replay(agent)
        page.fill("#search", "full reasoning")
        assert page.locator("a.hit mark").first.text_content() == "Full reasoning"
        page.fill("#search", "no such words")
        assert page.locator(".empty").count() == 1
        page.fill("#search", "")
        page.get_by_role("button", name="Rejected answers").click()
        page.locator("a.hit").first.click()
        page.wait_for_selector(".detail")
        text = page.locator(".detail").text_content()
        for words in ("Short reason", "Full reasoning", "Notebook", "Answer rejected"):
            assert words in text, words
        assert UNSAFE in page.locator(".book .add").last.text_content()
        assert not page.locator("img").count()
        assert page.locator(".pitch").last.locator(".man").count() == 11
        for summary in page.locator("details summary").all():
            summary.click()
        healthy()

        # Saved match situations.
        open_replay("touchline")
        assert page.locator("a.row").count() == 3
        for i in range(3):
            page.locator("a.row").nth(i).click()
            page.wait_for_selector(".detail")
            assert page.locator(".step").count()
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
