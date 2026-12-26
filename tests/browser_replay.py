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

    def open_replay(folder, number=None):
        uri = render(root / folder).as_uri()
        page.goto("about:blank")
        page.goto(uri + (f"#{number}" if number else ""))
        page.wait_for_selector("h1")

    def healthy():
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()
        healthy()

    def visit(number):
        page.evaluate("document.activeElement.blur()")
        page.keyboard.type(str(number))
        page.wait_for_function("n => $('number').textContent === 'P' + n", arg=number)
        healthy()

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
        gap = pair["pair"]["delta"]
        shown = page.locator(".big").text_content().replace("−", "-")
        assert int(shown) == gap
        assert page.locator(".match").count() == 38
        healthy()
        visit(340)
        for i, run in enumerate(pair["runs"]):
            cells = page.locator("section").nth(i).locator("td:last-child")
            assert list(map(int, cells.all_text_contents())) == [
                row["pts"] for row in run["result"]["table"]
            ]
        page.select_option("#week", "0")
        for i, run in enumerate(pair["runs"]):
            cells = page.locator("section").nth(i).locator("td:last-child")
            assert list(map(int, cells.all_text_contents())) == [
                row["pts"] for row in run["weeks"][0]["table"]
            ]
        for number in (341, 100, 339):
            visit(number)
        page.locator(".fixtures a").last.click()
        page.wait_for_selector(".story")
        assert page.locator("#number").text_content() == "P338"
        for i, run in enumerate(pair["runs"]):
            score = "-".join(map(str, run["weeks"][-1]["games"][0]["score"]))
            assert page.locator(".versus strong").nth(i).text_content() == score
        click("Decisions in detail")
        for i, run in enumerate(pair["runs"]):
            answers = page.locator("section").nth(i).locator("pre:last-child")
            recorded_actions = [d["action"] for d in run["weeks"][-1]["decisions"]]
            assert [
                json.loads(text)["action"]
                for text in answers.all_text_contents()
                if "action" in json.loads(text)
            ] == recorded_actions
        click("Lineups")
        click("Kickoff")
        click("All events")
        page.keyboard.press("ArrowLeft")
        page.wait_for_function("$('number').textContent === 'P337'")
        page.go_back()
        page.wait_for_function("$('number').textContent === 'P338'")
        page.locator("#keys a").first.click()
        page.wait_for_selector(".strip")

        open_replay(recorded["run"], 301)
        click("Decisions in detail")
        notebook = page.locator(".notebook")
        notebook.first.locator("summary").first.click()
        request = notebook.first.locator("pre").first.text_content()
        assert json.loads(request)["text"] == unsafe
        assert not page.locator("main img").count()

        open_replay("positions")
        assert not page.locator(".big").count()
        assert "no score" in page.locator(".notice").text_content()
        visit(301)
        click("Lineups")
        click("Kickoff")
        positions = page.locator(".pitch").first.locator("b").all_text_contents()
        assert len(positions) == 11 and {"RB", "LB", "GK"}.issubset(positions), (
            positions
        )
        open_replay("touchline")
        for number in (201, 202, 203):
            visit(number)
            for name in ("Decisions in detail", "Lineups", "All events", "Story"):
                click(name)


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        with ZipFile("results/example.zip") as archive:
            archive.extractall(temp)
        browser = pw.chromium.launch()
        check(browser.new_page(), Path(temp))
        browser.close()
