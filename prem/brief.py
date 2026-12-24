"""Public manager materials shared by the local adapters and exported tasks."""

from pathlib import Path

DOCS = Path(__file__).with_name("manager_docs")
BRIEF = (DOCS / "BRIEF.md").read_text().strip()
REFERENCES = ("RULES.md", "ACTIONS.md", "GLOSSARY.md")
WORKSPACE = "## Using the workspace"
REPLY = """Return one JSON object with an action and a note for the next decision
(up to 400 characters). Example for a hold, with an illustrative stop ID.
{"action":{"stop":"01-CHE-FUL@45","hold":true},"note":""}
Use only the supplied observation, previous note and any correction. No tools."""


def assignment(sc):
    roster = (
        "with 2026/27 squads" if sc.roster == "2026-27" else "with simulated squads"
    )
    return (
        BRIEF.replace("{{club}}", sc.clubs[sc.club][0])
        .replace("{{roster}}", roster)
        .replace("{{matches}}", str(sc.weeks))
    )


def references():
    return "".join((DOCS / name).read_text() for name in REFERENCES).strip()


def model_prompt(brief, rules, reply=REPLY):
    return "\n\n".join((brief.strip(), rules.strip(), reply))
