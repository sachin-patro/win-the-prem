"""Shared starting points for tests."""

from prem.league import League, Scenario


def kickoff(**settings):
    """A Chelsea 2026/27 league before its first match, with its squad unchanged."""
    settings = dict(club="CHE", roster="2026-27") | settings
    league = League(Scenario(**settings))
    if league.deciding:
        league.submit_window(dict(week=1, enter=False))
    return league
