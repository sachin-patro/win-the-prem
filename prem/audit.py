"""Reproduce the frozen engine 1.2 development audit with the generated calendar."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import mean

from . import match
from .brief import BRIEF, SHORT_REPLY, model_prompt, references
from .decisions import MAX_ATTEMPTS
from .football import hold, opening, require, touchline
from .league import DEVELOPMENT, PANEL, League, Scenario
from .model import Model
from .runner import commit, save
from .study import interval

CLUBS = (*PANEL, "CHE")
POLICIES = ("adaptive", "hold", "no_transfers", "strongest", "weakest")


def choose(obs, policy):
    if obs["phase"] == "touchline":
        return touchline(obs) if policy in ("adaptive", "no_transfers") else hold(obs)
    if policy == "no_transfers":
        return opening(dict(obs, market=[]))
    if policy == "weakest":
        # Invert selection order only. The engine always uses the real ratings.
        obs = dict(obs, squad=[dict(p, rating=-p["rating"]) for p in obs["squad"]])
    return opening(obs, strongest=policy in ("strongest", "weakest"))


def season(sc, policy):
    league = League(sc)
    obs = league.observe()
    events = Counter()
    while not league.done:
        week = league.week
        obs = commit(league, obs, choose(obs, policy))
        # Count one league per seed, not overlapping fixtures from other runs.
        if league.week != week and sc.club == "FUL" and policy == "adaptive":
            for game in league.last_week["games"]:
                events["fixtures"] += 1
                events["goals"] += sum(game["score"])
                for e in game["events"]:
                    if e["kind"] == "red":
                        events["second_yellow" if e["second"] else "straight_red"] += 1
                    if e["kind"] in ("injury", "emergency"):
                        events[e["kind"]] += 1
    row = next(r for r in obs["table"] if r["club"] == sc.club)
    require(row["p"] == 38 and len(league.results) == 380, "Incomplete season")
    return row["pts"], events


def opener(sc, reverse):
    """Same first fixture and decisions, flipping only the XI list order."""
    league = League(sc)
    action = opening(league.observe(), strongest=True)
    if reverse:
        action["xi"].reverse()
    obs = league.submit_matchweek(action)
    while league.current["minute"] < 90:
        match.advance(league.current, hold(obs))
        obs = league.observe()
    return obs["score"], league.current["events"]


def trial(pair):
    seed, club = pair
    sc = Scenario(club=club, seed=seed, roster="2026-27", calendar=1)
    points = {}
    totals = Counter()
    for policy in POLICIES:
        points[policy], events = season(sc, policy)
        totals.update(events)
    normal, events = opener(sc, False)
    reversed_xi, reordered_events = opener(sc, True)
    return dict(
        seed=seed,
        club=club,
        points=points,
        events=dict(totals),
        opener=normal,
        reversed_xi=reversed_xi,
        same_events=events == reordered_events,
    )


def contrast(rows, left, right):
    groups = {}
    for row in rows:
        p = row["points"]
        groups.setdefault(row["seed"], []).append(p[left] - p[right])
    deltas = [d for group in groups.values() for d in group]
    return dict(
        mean=round(mean(deltas), 3),
        ci95=interval(groups),
        wins=sum(d > 0 for d in deltas),
        ties=deltas.count(0),
    )


def outcome(score):
    goals, conceded = score
    return (goals > conceded) - (goals < conceded)


def summarize(rows):
    totals = Counter()
    for row in rows:
        totals.update(row["events"])
    require(
        totals["fixtures"] == 380 * len({r["seed"] for r in rows}), "Missing league"
    )
    return dict(
        pairs=len(rows),
        points={
            key: round(mean(r["points"][key] for r in rows), 3) for key in POLICIES
        },
        contrasts={
            f"{a}_minus_{b}": contrast(rows, a, b)
            for a, b in (
                ("adaptive", "hold"),
                ("adaptive", "no_transfers"),
                ("adaptive", "strongest"),
                ("strongest", "weakest"),
            )
        },
        league=dict(totals),
        different_openers=sum(r["opener"] != r["reversed_xi"] for r in rows),
        different_outcomes=sum(
            outcome(r["opener"]) != outcome(r["reversed_xi"]) for r in rows
        ),
    )


def protocol():
    """Reproduce the original short-note contract for the frozen 1.2 audit."""
    metadata = Model().metadata
    return dict(
        max_attempts=MAX_ATTEMPTS,
        player_ids=metadata["player_ids"],
        max_note=metadata["max_note"],
        max_tokens=metadata["max_tokens"],
        prompt_template_sha256=sha256(
            model_prompt(BRIEF, references(), SHORT_REPLY).encode()
        ).hexdigest(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--seeds",
        type=int,
        default=len(DEVELOPMENT),
        choices=range(1, len(DEVELOPMENT) + 1),
    )
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 9))
    args = parser.parse_args()
    pairs = [(seed, club) for seed in DEVELOPMENT[: args.seeds] for club in CLUBS]
    if args.workers == 1:
        rows = list(map(trial, pairs))
    else:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(args.workers) as pool:
            rows = list(pool.map(trial, pairs))
    summary = summarize(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    save(
        args.output,
        dict(
            protocol=protocol(),
            example_scenario=Scenario(
                club=CLUBS[0], roster="2026-27", calendar=1
            ).manifest(),
            summary=summary,
            rows=rows,
        ),
    )
    print(summary)


if __name__ == "__main__":
    main()
