"""Public manager materials shared by the local adapters and exported tasks."""

from pathlib import Path

DOCS = Path(__file__).with_name("manager_docs")
BRIEF = (DOCS / "BRIEF.md").read_text().strip()
REFERENCES = ("RULES.md", "ACTIONS.md", "GLOSSARY.md")
WORKSPACE = "## Using the workspace"
REPLY = """# Required response

Return a single JSON object. Always put the entire decision from the examples
above inside the top-level "action" field. Put any note for your next turn
in "note" (up to 400 characters). Use the actual week, stop and squad numbers.

Example before kickoff
{"action":{"week":1,"formation":"4-4-2","xi":["1","2","3","4","5","6","7","8","9","10","11"],"bench":["12","13"],"press":"balanced","route":"central","cover":"balanced","outlet":false},"note":""}

Example at a touchline stop
{"action":{"stop":"01-CHE-FUL@45","hold":true},"note":""}

On a retry, read `correction.error` and revise `correction.previous_action`
(or `previous_response` for a malformed reply). Send the whole decision again.
Use only the supplied observation, previous note and any correction. No tools."""


def assignment(sc):
    roster = (
        "with 2026/27 squads" if sc.roster == "2026-27" else "with simulated squads"
    )
    return (
        BRIEF.replace("{{club}}", sc.clubs[sc.club][0])
        .replace("{{roster}}", roster)
        .replace(
            "{{matches}} matches",
            "one match" if sc.weeks == 1 else f"{sc.weeks} matches",
        )
    )


def references():
    return "".join((DOCS / name).read_text() for name in REFERENCES).strip()


def model_prompt(brief, rules, reply=REPLY):
    return "\n\n".join((brief.strip(), rules.strip(), reply))
