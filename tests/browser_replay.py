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
from prem.study import evaluate
from prem.viewer import data, render


def check(page, root):
    pair = data(root / "paired")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(4000)

    def open_replay(folder):
        page.goto(render(root / folder).as_uri())
        page.wait_for_selector("article")

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    evaluate(
        root / "positions",
        [Scenario(club="CHE", roster="2026-27", preset="single")],
        "fake",
    )
    unsafe = '<img src=x onerror="alert(1)">'

    def client(body):
        data = fake_client(body)
        message = data["choices"][0]["message"]
        state = json.loads(body["messages"][-1]["content"])
        if not state.get("notebook_results"):
            op = (
                dict(op="append", text=unsafe)
                if state["observation"]["phase"] == "prematch"
                else dict(op="read")
            )
            message["content"] = json.dumps(dict(notebook=op))
        return data

    recorded = run_season(Scenario(preset="single"), "fake", Model(client=client), root)
    for width in (390, 1200):
        page.set_viewport_size({"width": width, "height": 860})
        open_replay("paired")
        assert page.locator(".fixture").count() == 5
        assert page.locator(".plot polyline").count() == 1
        click("Points")
        page.locator("#compare").check()
        assert page.locator(".plot polyline").count() == 2
        click("Table")
        for i, run in enumerate(pair["runs"]):
            cells = page.locator("article").nth(i).locator("td:last-child")
            assert list(map(int, cells.all_text_contents())) == [
                row["pts"] for row in run["result"]["table"]
            ]
        click("Overview")
        page.locator(".point").last.click()
        click("Decisions")
        click("75′")
        for i, run in enumerate(pair["runs"]):
            raw = page.locator("article").nth(i).locator("pre").nth(1)
            assert json.loads(raw.text_content())["action"] == next(
                d["action"]
                for d in run["weeks"][-1]["decisions"]
                if d["observation"].get("minute") == 75
            )
        click("Lineups")
        page.select_option("#game", "1")
        assert not page.locator("[data-panel=Decisions]").count()
        click("← Back to overview")
        click("Club")

        open_replay(recorded["run"])
        page.locator(".point").first.click()
        click("Decisions")
        notebook = page.locator(".notebook")
        notebook.locator("summary").click()
        assert (
            json.loads(notebook.locator("pre").first.text_content())["text"] == unsafe
        )
        assert not notebook.locator("img").count()
        click("45′")
        notebook.locator("summary").click()
        assert json.loads(notebook.locator("pre").last.text_content())["text"] == unsafe
        assert not notebook.locator("img").count()

        open_replay("positions")
        page.locator(".point").first.click()
        click("Lineups")
        click("Kickoff")
        positions = page.locator(".pitch").first.locator("b").all_text_contents()
        assert len(positions) == 11 and {"RB", "LB", "GK"}.issubset(positions), (
            positions
        )
        click("Full time")
        open_replay("touchline")
        page.locator("#compare").check()
        for i in range(3):
            page.select_option("#case", str(i))
            click("Decisions")
            click("Lineups")
            click("Highlights")
            click("Full time")


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        with ZipFile("results/example.zip") as archive:
            archive.extractall(temp)
        browser = pw.chromium.launch()
        check(browser.new_page(), Path(temp))
        browser.close()
