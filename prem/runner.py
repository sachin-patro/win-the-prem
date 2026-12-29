"""Decision protocol and deterministic, append-only local runs."""

import json
from functools import partial
from hashlib import sha256
from pathlib import Path
from statistics import mean

from . import VERSION
from .decisions import MAX_ATTEMPTS, AttemptsExhausted, decide, diagnostics
from .decisions import scripted as scripted
from .football import hold, opening, require
from .league import SHOP, SHORT, League, Scenario, standings
from .notebook import JOURNAL, LEGACY_POLICY, ON_DEMAND_POLICY, POLICY, Notebook, stamp
from .numbers import PLAYER_IDS, SquadNumbers
from .reference import REFERENCE
from .trace import TRACE
from .trace import write as write_trace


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


def strongest(obs, error):
    if obs["phase"] == "window":
        return dict(week=obs["week"], enter=False)
    return opening(obs, strongest=True) if obs["phase"] == "prematch" else hold(obs)


def manifest(
    sc,
    manager,
    metadata,
    *,
    attempts=MAX_ATTEMPTS,
    engine=VERSION,
    legacy=False,
    reference=REFERENCE,
):
    info = dict(
        **sc.manifest(engine=engine),
        manager=manager,
        controller=metadata,
        attempts=attempts,
        observations_per_turn=1,
    )
    if not legacy:
        info["observation_protocol"] = 2
    # Runs without this field used the original adaptive script.
    if reference is not None:
        info["reference"] = reference
    digest = sha256(json.dumps(info, sort_keys=True).encode()).hexdigest()[:12]
    return dict(run=f"{sc.club}-{sc.preset}-{sc.seed}-{manager}-{digest}", **info)


def commit(league, obs, action):
    if obs["phase"] == "window":
        return league.submit_window(action)
    if obs["phase"] == "prematch":
        return league.submit_matchweek(action)
    return league.submit_touchline_action(action)


def recover_tail(path):
    """A newline is the commit marker. Keep a torn last write for inspection."""
    path.touch(exist_ok=True)
    raw = path.read_bytes()
    if raw and not raw.endswith(b"\n"):
        end = raw.rfind(b"\n") + 1
        path.with_suffix(".partial").write_bytes(raw[end:])
        with path.open("r+b") as journal:
            journal.truncate(end)


def replay(folder, verify=True, *, notebook=None, numbers=None):
    """Rebuild a run from its decisions. A given notebook and squad numbers are
    left as the run had them, so a resumed manager sees the same references."""
    folder = Path(folder)
    info = read(folder / "manifest.json")
    sc = Scenario(
        calendar=info["calendar"], market=info.get("market", SHOP), **info["settings"]
    )
    legacy = "observation_protocol" not in info
    require(
        info["attempts"] in (2, MAX_ATTEMPTS)
        and manifest(
            sc,
            info["manager"],
            info["controller"],
            attempts=info["attempts"],
            engine=info["engine"],
            legacy=legacy,
            reference=info.get("reference"),
        )
        == info,
        "Incompatible manifest",
    )
    memory = info["controller"].get("memory")
    require(
        memory is None
        or memory in ((LEGACY_POLICY,) if legacy else (ON_DEMAND_POLICY, POLICY)),
        "Incompatible memory policy",
    )
    book = notebook or (Notebook(folder, sc, policy=memory) if memory else None)
    if numbers is None and info["controller"].get("player_ids") == PLAYER_IDS:
        numbers = SquadNumbers()
    league = League(sc, engine=info["engine"])
    obs = league.observe()
    weeks = iter(lines(folder / "matches.jsonl"))
    rebuilt = folder / "matches.rebuilt"
    if not verify:
        recover_tail(folder / "decisions.jsonl")
        rebuilt.write_text("")
    rows = list(lines(folder / "decisions.jsonl"))
    for row in rows:
        if legacy:
            obs.pop("remaining_fixtures", None)
            obs.pop("recent_minutes", None)
            if obs.get("last_match"):
                obs["last_match"].pop("totals")
                obs["last_match"].pop("recent_minutes")
        require(obs == row["observation"], "Divergent observation")
        # Numbers follow what the manager was shown, and delegated stops were not.
        if numbers and row.get("source") != "adaptive":
            numbers.observe(obs)
        week = league.week
        if memory:
            require(row["week"] == week, "Divergent notebook week")
        obs = commit(league, obs, row["action"])
        if week != league.week:
            if book:
                book.remember(league.reports[week], numbers)
            if verify:
                require(next(weeks, None) == league.last_week, "Divergent week log")
            else:
                with rebuilt.open("a") as f:
                    print(encode(league.last_week), file=f)
    if memory:
        if not verify:
            recover_tail(folder / JOURNAL)
        book.restore(lines(folder / JOURNAL), rows, league.week, obs, verify=verify)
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


def summary(league, info, rows, usage, failure, failure_type, rejected):
    assigned = [d for d in rows if d["source"] != "adaptive"]
    metrics = diagnostics(
        len(assigned),
        sum(not d["errors"] for d in assigned),
        sum(len(d["errors"]) for d in assigned) + len(rejected),
        bool(rejected),
    )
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
        failure_type=failure_type,
        pending_errors=rejected,
        **metrics,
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
    book = None
    if "memory" in info["controller"]:
        require(info["controller"]["memory"] == POLICY, "Incompatible memory policy")
        book = Notebook(folder, sc)
    numbers = (
        SquadNumbers() if info["controller"].get("player_ids") == PLAYER_IDS else None
    )
    pending = folder / "pending.json"
    rejected = []
    if resume:
        require(info == read(folder / "manifest.json"), "Incompatible run")
        league = replay(folder, verify=False, notebook=book, numbers=numbers)
        rows = list(lines(folder / "decisions.jsonl"))
        last = read(folder / "result.json") if (folder / "result.json").exists() else {}
        # If a process died between committing the choice and removing the
        # checkpoint, the completed journal entry takes precedence.
        state = read(pending) if pending.exists() else {}
        if state and state["index"] == len(rows):
            rejected = state["errors"]
            if last.get("pending_errors") != rejected:
                last = state["usage"]
        elif last.get("decisions") == len(rows):
            rejected = last.get("pending_errors", [])
        elif rows:
            last = rows[-1]["usage"]
        if book and book.events:
            latest = book.events[-1]["usage"]
            if latest["calls"] > last.get("calls", 0):
                last = latest
        if hasattr(controller, "restore"):
            controller.restore(rows, last)
            if rejected and state:
                controller.note = state["note"]
    else:
        folder.mkdir(mode=0o700 if book else 0o777, exist_ok=False, parents=True)
        save(folder / "manifest.json", info)
        league = League(sc)
        rows = []
        if book:
            (folder / JOURNAL).touch()
            book.publish()
    obs = league.observe()
    failure = failure_type = None
    recover_tail(folder / TRACE)
    write_trace(folder / TRACE, event="resumed" if resume else "started")

    def trace(view, **reply):
        # Reflection belongs to the match just finished, not the next decision.
        reflection = view["phase"] == "full_time"
        write_trace(
            folder / TRACE,
            event="reply",
            decision=len(rows) + int(not reflection),
            week=view["week"] if reflection else league.week,
            phase=view["phase"],
            minute=90 if reflection else view.get("minute", 0),
            **reply,
        )

    if hasattr(controller, "trace"):
        controller.trace = trace

    def checkpoint(errors):
        save(
            pending,
            dict(
                index=len(rows),
                week=league.week,
                stop=obs.get("stop"),
                phase=obs["phase"],
                errors=errors,
                note=getattr(controller, "note", ""),
                usage=getattr(controller, "usage", {}),
            ),
        )

    with (
        (folder / "decisions.jsonl").open("a") as journal,
        (folder / "matches.jsonl").open("a") as games,
    ):
        try:
            while True:
                # On resume a requested reflection may still be open, even
                # after the last match. Completed sessions make no calls.
                if book and not league.current and league.week - 1 in book.reflections:
                    previous = rows[-1]
                    where = stamp(len(rows), previous["week"], previous["observation"])
                    final = book.reports[previous["week"]]
                    where.update(phase="full_time", minute=90)
                    book.consult(controller, where, final, None, rows=rows)
                if league.done:
                    break
                if limit is not None and len(rows) >= limit:
                    failure = failure_type = "paused"
                    break
                week = league.week
                policy = (
                    None if sc.control == "prematch" and league.current else controller
                )
                if policy and book:
                    policy = partial(
                        book.consult, policy, stamp(len(rows) + 1, week, obs), rows=rows
                    )
                action, new = decide(
                    obs,
                    policy,
                    lambda a, state=obs: commit(league, state, a),
                    numbers,
                    errors=rejected,
                    checkpoint=checkpoint,
                )
                item = dict(
                    week=week,
                    observation=obs,
                    action=action,
                    errors=rejected,
                    attempts=len(rejected) + 1 if policy is not None else 0,
                    first_attempt_valid=not rejected if policy is not None else None,
                    source=manager if policy is not None else "adaptive",
                    reason=getattr(controller, "reason", "") if policy else "",
                    note=getattr(controller, "note", ""),
                    usage=getattr(controller, "usage", {}).copy(),
                )
                journal.write(encode(item) + "\n")
                journal.flush()
                rows.append(item)
                if rejected:
                    pending.unlink(missing_ok=True)
                rejected = []
                if week != league.week:
                    if book:
                        book.remember(league.reports[week], numbers)
                    print(encode(league.last_week), file=games, flush=True)
                obs = new
        except AttemptsExhausted as exc:
            failure_type = "attempts_exhausted"
            failure = str(exc)
        except (ProviderFailure, EOFError, KeyboardInterrupt) as exc:
            failure_type = (
                "provider" if isinstance(exc, ProviderFailure) else "interrupted"
            )
            failure = f"{type(exc).__name__} {exc}"
    if failure_type == "interrupted":
        league = replay(folder, verify=False)
        rows = list(lines(folder / "decisions.jsonl"))
        if pending.exists() and read(pending)["index"] < len(rows):
            rejected = []
            pending.unlink()
    usage = dict(calls=0, tokens=0, cost=None)
    usage.update(getattr(controller, "usage", {}))
    result = summary(league, info, rows, usage, failure, failure_type, rejected)
    save(folder / "result.json", result)
    write_trace(folder / TRACE, event="finished" if league.done else "stopped")
    return result
