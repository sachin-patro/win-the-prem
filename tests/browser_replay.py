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

    def open_replay(folder, name=""):
        uri = render(root / folder).as_uri()
        page.goto("about:blank")
        page.goto(uri + "#" + name)
        page.wait_for_selector("h1, .match")

    def healthy():
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()
        healthy()

    def visit(name):
        page.evaluate("name => { location.hash = name }", name)
        page.wait_for_function("name => last === '#' + name", arg=name)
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
        healthy()
        lead = page.locator(".lead").text_content()
        assert f"{pair['runs'][0]['weeks'][-1]['row']['pts']} points" in lead
        assert str(abs(pair["pair"]["delta"])) in lead
        assert page.locator("a.row").count() == 38
        visit("table")
        points = page.locator(".row span:last-child").all_text_contents()
        assert list(map(int, points)) == [
            row["pts"] for row in pair["runs"][0]["result"]["table"]
        ]
        visit("matches")
        page.locator("a.row").last.click()
        page.wait_for_selector(".match")
        week = [run["weeks"][-1] for run in pair["runs"]]
        for i, name in enumerate(("Strongest XI", "Baseline coach")):
            click(name)
            score = "–".join(map(str, week[i]["games"][0]["score"]))
            assert page.locator(".match strong").text_content() == score
            answers = [
                json.loads(text) for text in page.locator("pre").all_text_contents()
            ]
            assert [a["action"] for a in answers if "action" in a] == [
                d["action"] for d in week[i]["decisions"]
            ]
        page.get_by_role("link", name="Previous").click()
        page.wait_for_function("last === '#match-37'")
        page.go_back()
        page.wait_for_function("last === '#match-38'")

        open_replay(recorded["run"], "match-1")
        page.get_by_text("Every decision in full").click()
        notebook = page.get_by_text("Notebook before this decision").first
        notebook.click()
        assert (
            "onerror" in page.locator("details[open] details[open] pre").text_content()
        )
        assert not page.locator("main img").count()
        healthy()

        open_replay("positions")
        assert "isn’t scored" in page.locator(".lead").text_content()
        open_replay("touchline")
        assert page.locator("a.row").count() == 3
        for i in (1, 2, 3):
            visit(f"case-{i}")
            click("No change")


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        with ZipFile("results/example.zip") as archive:
            archive.extractall(temp)
        browser = pw.chromium.launch()
        check(browser.new_page(), Path(temp))
        browser.close()
