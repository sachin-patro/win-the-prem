"""Decision protocol and deterministic, append-only local runs."""

import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from statistics import mean

from .football import Invalid, hold, opening, require, touchline
from .league import SHORT, League, Scenario, standings
from .numbers import PLAYER_IDS, SquadNumbers


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text())


def lines(path):
    with path.open() as f:
        for line in f:
            yield json.loads(line)


def scripted(obs):
    return opening(obs) if obs["phase"] == "prematch" else touchline(obs)


def strongest(obs, error):
    return opening(obs, strongest=True) if obs["phase"] == "prematch" else hold(obs)


def manifest(sc, manager, metadata):
    info = dict(
        **sc.manifest(),
        manager=manager,
        controller=metadata,
        attempts=2,
        observations_per_turn=1,
    )
    digest = sha256(json.dumps(info, sort_keys=True).encode()).hexdigest()[:12]
    return dict(run=f"{sc.club}-{sc.preset}-{sc.seed}-{manager}-{digest}", **info)


def commit(league, obs, action):
    if obs["phase"] == "prematch":
        return league.submit_matchweek(action)
    return league.submit_touchline_action(action)


def decide(obs, controller, accept, numbers=None):
    """Validation has no side effects. Attempt accounting belongs to the runner."""
    errors = []
    if controller:
        view = numbers.observe(obs) if numbers else obs
        for _ in range(2):
            choice = None
            try:
                choice = controller(
                    deepcopy(view), errors[-1]["error"] if errors else None
                )
                action = numbers.decode(choice) if numbers else choice
                return action, accept(action), errors, False
            except Invalid as exc:
                errors.append(dict(action=choice, error=str(exc)))
    choice = scripted(obs)
    return choice, accept(choice), errors, bool(errors)


def recover_tail(path):
    """A newline is the commit marker. Keep a torn last write for inspection."""
    path.touch(exist_ok=True)
    raw = path.read_bytes()
    if raw and not raw.endswith(b"\n"):
        end = raw.rfind(b"\n") + 1
        path.with_suffix(".partial").write_bytes(raw[end:])
        with path.open("r+b") as journal:
            journal.truncate(end)


def replay(folder, verify=True):
    folder = Path(folder)
    info = read(folder / "manifest.json")
    sc = Scenario(**info["settings"])
    require(
        manifest(sc, info["manager"], info["controller"]) == info,
        "Incompatible manifest",
    )
    league = League(sc)
    obs = league.observe()
    weeks = iter(lines(folder / "matches.jsonl"))
    rebuilt = folder / "matches.rebuilt"
    if not verify:
        recover_tail(folder / "decisions.jsonl")
        rebuilt.write_text("")
    for row in lines(folder / "decisions.jsonl"):
        require(obs == row["observation"], "Divergent observation")
        week = league.week
        obs = commit(league, obs, row["action"])
        if week != league.week:
            if verify:
                require(next(weeks, None) == league.last_week, "Divergent week log")
            else:
                with rebuilt.open("a") as f:
                    print(encode(league.last_week), file=f)
    if verify:
        require(next(weeks, None) is None, "Unexpected matchweek")
        result = read(folder / "result.json")
        require(
            result["complete"] == league.done
            and result["table"] == standings(league.results, league.clubs)
            and result["signings"] == league.signings,
            "Result mismatch",
        )
    else:
        rebuilt.replace(folder / "matches.jsonl")
    return league


def summary(league, info, rows, usage, failure):
    table = standings(league.results, league.clubs)
    row = next(r for r in table if r["club"] == league.club)
    pre = [d["observation"] for d in rows if d["observation"]["phase"] == "prematch"]
    fitness = [
        mean(p["fit"] for p in o["squad"] if not p["out"])
        for o in pre
        if o["week"] in SHORT
    ]
    return dict(
        run=info["run"],
        complete=league.done,
        failure=failure,
        table=table,
        record=row,
        spend=league.sc.budget - league.budgets[league.club],
        signings=league.signings,
        invalid=sum(len(d["errors"]) for d in rows),
        fallbacks=sum(d["fallback"] for d in rows),
        decisions=len(rows),
        **usage,
        run_in_fitness=round(mean(fitness), 2) if fitness else None,
        available=round(mean(sum(not p["out"] for p in o["squad"]) for o in pre), 2)
        if pre
        else None,
    )


class ProviderFailure(RuntimeError):
    """An infrastructure failure is never a football decision."""


def run(sc, manager="adaptive", controller=None, root="runs", resume=False, limit=None):
    if manager == "strongest":
        controller = strongest
    if sc.control == "scripted":
        controller = None
    require(
        manager
        in ("adaptive", "strongest", "human", "fake", "model", "codex", "openrouter"),
        "Unknown manager",
    )
    require(
        controller or manager == "adaptive" or sc.control == "scripted",
        "Missing controller",
    )
    if hasattr(controller, "set_scenario"):
        controller.set_scenario(sc)
    info = manifest(sc, manager, getattr(controller, "metadata", {}))
    if hasattr(controller, "bind_run"):
        controller.bind_run(info["run"])
    folder = Path(root) / info["run"]
    if resume:
        require(info == read(folder / "manifest.json"), "Incompatible run")
        league = replay(folder, verify=False)
        rows = list(lines(folder / "decisions.jsonl"))
        if hasattr(controller, "restore"):
            controller.restore(
                rows,
                read(folder / "result.json")
                if (folder / "result.json").exists()
                else {},
            )
    else:
        folder.mkdir(exist_ok=False, parents=True)
        save(folder / "manifest.json", info)
        league = League(sc)
        rows = []
    numbers = (
        SquadNumbers() if info["controller"].get("player_ids") == PLAYER_IDS else None
    )
    if numbers:
        for row in rows:
            if sc.control != "prematch" or row["observation"]["phase"] == "prematch":
                numbers.observe(row["observation"])
    obs = league.observe()
    failure = None
    with (
        (folder / "decisions.jsonl").open("a") as journal,
        (folder / "matches.jsonl").open("a") as games,
    ):
        try:
            while not league.done:
                if limit is not None and len(rows) >= limit:
                    failure = "paused"
                    break
                week = league.week
                policy = (
                    None if sc.control == "prematch" and league.current else controller
                )
                action, new, errors, fallback = decide(
                    obs, policy, lambda a, state=obs: commit(league, state, a), numbers
                )
                item = dict(
                    week=week,
                    observation=obs,
                    action=action,
                    errors=errors,
                    fallback=fallback,
                    source="adaptive" if not policy or fallback else manager,
                    note=getattr(controller, "note", ""),
                    usage=getattr(controller, "usage", {}).copy(),
                )
                journal.write(encode(item) + "\n")
                journal.flush()
                rows.append(item)
                if week != league.week:
                    print(encode(league.last_week), file=games, flush=True)
                obs = new
        except (ProviderFailure, EOFError, KeyboardInterrupt) as exc:
            failure = f"{type(exc).__name__} {exc}"
    if failure and failure.startswith("KeyboardInterrupt"):
        league = replay(folder, verify=False)
        rows = list(lines(folder / "decisions.jsonl"))
    usage = dict(calls=0, tokens=0, cost=None)
    usage.update(getattr(controller, "usage", {}))
    result = summary(league, info, rows, usage, failure)
    save(folder / "result.json", result)
    return result
