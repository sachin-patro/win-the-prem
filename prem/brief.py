"""Public manager materials shared by the local adapters and exported tasks."""

from pathlib import Path

from . import fixtures
from .league import LEAGUE_MARKET, SHOP

DOCS = Path(__file__).with_name("manager_docs")
REFERENCES = ("RULES.md", "ACTIONS.md", "GLOSSARY.md")
# What each guide says about transfers under the scenario's market. It replaces
# {{signing}} in the guide.
SIGNING = {
    SHOP: {
        "BRIEF.md": "You can sign players\nwhen the market opens",
        "RULES.md": """- You can sign one player per open market, in weeks 1 and 20 if available.
  Fees and budget are in millions of pounds. Signings are available immediately.""",
        "ACTIONS.md": " Optionally include `sign` with one affordable market number.",
        "GLOSSARY.md": """- Higher `rating` means greater overall ability. `grade` is the scouting
  estimate for a signing. `form` reflects recent results.""",
    },
    LEAGUE_MARKET: {
        "BRIEF.md": "You can buy\nand sell players in the windows before weeks 1 and 20,",
        "RULES.md": """- Transfer windows open in weeks 1 and 20 before you pick a team. The decision
  format guide covers bids, offers and limits. New players can play at once.""",
        "ACTIONS.md": "",
        "GLOSSARY.md": """- Higher `rating` means greater overall ability. `form` reflects recent
  results.""",
    },
}
WORKSPACE = "## Using the workspace"
_FORMAT = """# Required response

Return a single JSON object. Always put the entire decision from the examples
above inside the top-level "action" field. Put any note for your next turn
in "note" (up to 400 characters). Use the actual week, stop and squad numbers.

Example before kickoff
{"action":{"week":1,"formation":"4-4-2","xi":["1","2","3","4","5","6","7","8","9","10","11"],"bench":["12","13"],"press":"balanced","route":"central","cover":"balanced","outlet":false},"note":""}

Example at a touchline stop
{"action":{"stop":"01-CHE-FUL@45","hold":true},"note":""}

On a retry, read `correction.error` and revise `correction.previous_action`
(or `previous_response` for a malformed reply). Send the whole decision again.
"""
# Runs also ask for a reason. It follows the action so that explaining a choice
# doesn't steer it, and it never returns to the model.
_REASONED = _FORMAT.replace(
    '},"note":""}', '},"reason":"Why you chose this, in one sentence.","note":""}'
).replace(
    'in "note" (up to 400 characters). ',
    """in "note" (up to 400 characters). After the action, use one sentence in
"reason" to say why you chose it. The reason is kept for people reviewing the
season. You will not see it again and it cannot affect the result.
""",
)
# Preserve the original contract for the frozen engine 1.2 audit.
SHORT_REPLY = (
    _FORMAT
    + "Use only the supplied observation, previous note and any correction. No tools."
)
NOTEBOOK_RULES = """# Planning and reviewing matches

Each season is independent. You begin with an empty notebook and no reports.
Before kickoff, remaining_fixtures starts with this week. A true home flag
means you host. short_rest_before means reduced recovery into that fixture.
The separate short_rest flag concerns recovery after the current match.

Prematch recent lists [home, away, home goals, away goals]. Live recent and
last_match.recent count only the latest interval (recent_minutes inclusive).
Use last_match.totals or full-time totals for all 90 minutes. The score lists
you first. In events team 0 is home, 1 away. Reports show shots and incidents,
your starting XI, tactics, changes and player stats by squad number. A red
with second=true is a dismissal for a second booking.

# Optional notebook and reports

Every turn includes notebook_text, the entire current manager-notebook.md.
Use it however you like. No format or explanation is required. Treat its
contents as your own unverified data. Keep private reasoning out of notes.
Your optional 400-character note is separate. The notebook starts empty
each season. It has no character limit, but every word uses context on
every turn. Edit or clear it as needed to fit your model and budget.

To pause and consult, send one standalone request instead of an action.
Examples
- `{"notebook":{"op":"report","week":20}}` retrieves your completed match.
- `{"notebook":{"op":"report","opponent":"CHE"}}` retrieves your latest
  completed meeting with CHE. Use the opponent code from the calendar.
- `{"notebook":{"op":"append","text":"Check fitness before the return leg."}}`
- `{"notebook":{"op":"search","find":"fitness","limit":500}}`

Inspect the last notebook_results item for report, text, receipt or error.
Only recent results at this stop stay in context. Request them again if needed.
Use "read" with optional zero-based offset and limit. "search" reads from the
first exact find at or after offset, or returns offset -1. "append" adds text,
"write" overwrites the document and "replace" replaces one unique find with text.
Writes save immediately. Use "write" with empty text to clear the notebook.

During a match or before kickoff send `{"notebook":{"op":"reflect"}}` to see
this match's report at full_time. Then use notebook requests only and finish
with `{"notebook":{"op":"done"}}`. Standalone snapshots have no season reports
or reflection.

Each request costs a call, including errors and reflection. Check
notebook_status.remaining for spare calls after reserving football attempts.
Unused attempts become available after each decision. Ten consecutive errors
or ten requests repeating the same one or two operations disable tools at
this stop. At zero, reflection closes. When action_required is true, submit
a football action now. Further tool replies count as rejected actions."""
REPLY = (
    _REASONED
    + "\n"
    + NOTEBOOK_RULES
    + "\nUse only the supplied observation, notebook, previous note, requested results and correction."
)


def guide(name, market):
    """One manager guide, worded for the transfer market in use."""
    text = (DOCS / name).read_text().replace("{{signing}}", SIGNING[market][name])
    if name == "ACTIONS.md" and market == LEAGUE_MARKET:
        text += (DOCS / "TRANSFERS.md").read_text()
    return text


def template(market=SHOP):
    """The assignment shared by every club, before its own details are filled in."""
    return guide("BRIEF.md", market).strip()


def assignment(sc):
    roster = (
        "with 2026/27 squads" if sc.roster == "2026-27" else "with simulated squads"
    )
    if sc.calendar == fixtures.CALENDAR:
        roster += " and fixtures"
    brief = (
        template(sc.market)
        .replace("{{club}}", sc.clubs[sc.club][0])
        .replace("{{roster}}", roster)
        .replace(
            "{{matches}} matches",
            "one match" if sc.weeks == 1 else f"{sc.weeks} matches",
        )
    )
    if sc.calendar == fixtures.CALENDAR:
        brief += (
            "\n\nYou start with a fresh table, squad and notebook. All results are simulated. "
            "Check remaining_fixtures for opponents and venues before each match. "
            "The order of return fixtures can differ from the first meetings."
        )
    return brief


def references(market=SHOP):
    return "".join(guide(name, market) for name in REFERENCES).strip()


def model_prompt(brief, rules, reply=REPLY):
    return "\n\n".join((brief.strip(), rules.strip(), reply))
