"""Command line entry points for the local simulator."""

import argparse
import json

from .decisions import MAX_ATTEMPTS
from .football import Invalid, hold, touchline
from .league import CONTROLS, PRESETS, Scenario
from .match import advance, observe, score
from .numbers import PLAYER_IDS, SquadNumbers
from .openrouter import Budget, add_options, options
from .runner import replay, run, scripted
from .scenarios import SIGNALS, friendly, load


def human(obs, default):
    print(json.dumps(obs, ensure_ascii=False))
    print("Suggested:", json.dumps(default))
    line = input("Enter accepts, h holds at a stop, or submit JSON > ").strip()
    if not line:
        return default
    if line == "h" and "stop" in obs:
        return hold(obs)
    try:
        return json.loads(line)
    except ValueError as e:
        raise Invalid("Malformed JSON") from e


def play(args):
    m = load(args.snapshot) if args.snapshot else advance(friendly(args.seed))
    start = 0
    while True:
        for e in m["events"][start:]:
            print(
                e["minute"],
                m["sides"][e["team"]]["club"],
                e["kind"],
                *(
                    f"{k}={v}"
                    for k, v in e.items()
                    if k not in ("minute", "team", "kind")
                ),
            )
        start = len(m["events"])
        if m["minute"] == 90:
            break
        obs = observe(m)
        default = touchline(obs)
        for _ in range(MAX_ATTEMPTS):
            try:
                action = default if args.auto else human(obs, default)
                advance(m, action)
                break
            except Invalid as e:
                print(e)
        else:
            raise SystemExit("Incomplete match. No legal choice after ten attempts.")
    home, away = score(m)
    print(f"FT FUL {home} – {away} BRE")


def human_manager(obs, error):
    if error:
        print("Rejected", error)
    return human(obs, scripted(obs))


human_manager.metadata = {"player_ids": PLAYER_IDS}


def scenario_args(cmd, *, evaluation=False):
    cmd.add_argument("--club", default="FUL")
    cmd.add_argument("--roster", choices=["simulated", "2026-27"], default="simulated")
    seeds = cmd.add_mutually_exclusive_group()
    seeds.add_argument("--seed", type=int, default=1)
    if evaluation:
        seeds.add_argument("--panel", choices=["dev", "held"])
        seeds.add_argument(
            "--trials",
            choices=["dev", "held"],
            help="Three full seasons with one club and paired seeds (requires --roster 2026-27)",
        )
    cmd.add_argument("--preset", choices=PRESETS, default="standard")
    cmd.add_argument("--control", choices=CONTROLS, default="full")
    cmd.add_argument("--depth", type=int)
    cmd.add_argument(
        "--budget",
        type=int,
        help="Transfer money in £m (default 100 with 2026-27 squads, 45 with simulated)",
    )
    cmd.add_argument("--noisy", action="store_true")
    cmd.add_argument("--injury", action="store_true")
    cmd.add_argument("--root", default="runs")
    cmd.add_argument("--resume", action="store_true")


def scenario(args):
    return Scenario(
        **{
            k: getattr(args, k)
            for k in (
                "club",
                "roster",
                "seed",
                "preset",
                "control",
                "depth",
                "budget",
                "noisy",
                "injury",
            )
        }
    )


def season(args):
    from .study import controller

    result = run(
        scenario(args),
        args.manager,
        human_manager
        if args.manager == "human"
        else controller(args.manager, args.model, args.ledger),
        args.root,
        args.resume,
    )
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("signings", "table")},
            indent=2,
        )
    )
    print("Saved", args.root + "/" + result["run"])
    return result["complete"]


def verify(args):
    league = replay(args.path)
    print(
        "Verified",
        len(league.results),
        "fixtures and",
        len(league.signings),
        "transfers",
    )


def benchmark(args):
    from dataclasses import replace

    from .league import DEVELOPMENT, HELD_OUT, PANEL
    from .study import compare, evaluate

    sc = scenario(args)
    scenarios = [sc]
    if args.panel:
        seeds = DEVELOPMENT if args.panel == "dev" else HELD_OUT
        scenarios = [replace(sc, club=c, seed=i) for c in PANEL for i in seeds]
    elif args.trials:
        seeds = DEVELOPMENT if args.trials == "dev" else HELD_OUT
        scenarios = [replace(sc, seed=i) for i in seeds[:3]]
    if len(args.models) > 1:
        complete = compare(args.root, scenarios, args.models, args.ledger, args.resume)
        print(args.root + "/comparison.md")
        return complete
    result = evaluate(
        args.root,
        scenarios,
        args.manager,
        args.models[0],
        args.resume,
        budget=args.ledger,
    )
    print({k: v for k, v in result.items() if k != "pairs"})
    print(args.root + "/report.md")
    return result["success"]


def touch(args):
    from .study import touch_study

    result = touch_study(
        args.root, args.manager, args.model, args.count, budget=args.ledger
    )
    return all("failure" not in row for row in result.values())


def calibration(args):
    from .calibration import calibrate

    calibrate(args.root, args.club)


def view(args):
    from .crests import load
    from .viewer import render

    crests = None if args.no_crests else load
    print(render(args.path, args.pair, args.output, crests))


def squad_list(args):
    from .league import League

    obs = League(Scenario(club=args.club, roster="2026-27")).observe()
    players = SquadNumbers().observe(obs)["squad"]
    from .fc27 import KEEPERS, OUTFIELD

    print("2026/27 · GW16 · FC 27 base ratings /99 · * estimated")
    for keepers, fields in ((False, OUTFIELD), (True, KEEPERS)):
        keys = ["stamina", *fields]
        print("No. Role OVR", " ".join(k[:3].upper() for k in keys), "Player")
        for p in players:
            if (p["role"] == "G") != keepers:
                continue
            print(
                f"{p['id']:<4}{p['role']:>3} {p['rating']:>3}",
                " ".join(f"{p['attributes'][k]:>3}" for k in keys),
                p["name"] + (" *" if p["rating_source"] == "estimated" else ""),
                "/".join(p["positions"]),
            )


def main():
    parser = argparse.ArgumentParser(description="Win the Prem • simulated data")
    commands = parser.add_subparsers(required=True)
    roster = commands.add_parser("squad")
    roster.add_argument("--club", default="CHE")
    roster.set_defaults(run=squad_list)
    game = commands.add_parser("match")
    game.add_argument("--snapshot", choices=SIGNALS)
    game.add_argument("--seed", type=int, default=1)
    game.add_argument("--auto", action="store_true")
    game.set_defaults(run=play)
    league = commands.add_parser("season")
    scenario_args(league)
    league.add_argument(
        "--manager",
        choices=["human", "adaptive", "strongest", "codex", "openrouter"],
        default="adaptive",
    )
    league.add_argument("--model")
    league.set_defaults(run=season)
    check = commands.add_parser("replay")
    check.add_argument("path")
    check.set_defaults(run=verify)
    evaluate = commands.add_parser("evaluate")
    scenario_args(evaluate, evaluation=True)
    evaluate.add_argument(
        "--manager",
        choices=["strongest", "fake", "model", "codex", "openrouter"],
        default="strongest",
    )
    evaluate.add_argument(
        "--model",
        dest="models",
        action="append",
        help="Repeat to compare OpenRouter models",
    )
    evaluate.set_defaults(run=benchmark, root="runs/paired")
    study = commands.add_parser("touchline")
    study.add_argument(
        "--manager",
        choices=["adaptive", "fake", "model", "codex", "openrouter"],
        default="adaptive",
    )
    study.add_argument("--model")
    study.add_argument("--count", type=int, default=100)
    study.add_argument("--root", default="runs/touchline")
    study.set_defaults(run=touch)
    dev = commands.add_parser("calibrate")
    dev.add_argument("--root", default="runs/dev")
    dev.add_argument("--club", default="FUL")
    dev.set_defaults(run=calibration)
    viewer = commands.add_parser("view")
    viewer.add_argument("path")
    viewer.add_argument("--pair", type=int, default=1)
    viewer.add_argument("--output")
    viewer.add_argument(
        "--no-crests",
        action="store_true",
        help="use short club names and skip the crest download",
    )
    viewer.set_defaults(run=view)
    for cmd in (league, evaluate, study):
        add_options(cmd)
    args = parser.parse_args()
    if not hasattr(args, "manager"):
        return args.run(args)
    enabled = args.manager == "openrouter"
    if getattr(args, "trials", None):
        if args.roster != "2026-27":
            parser.error("--trials requires --roster 2026-27")
        if args.preset in ("single", "smoke") or args.control == "scripted":
            parser.error("--trials requires full seasons with candidate decisions")
    if hasattr(args, "models"):
        args.models = args.models or [None]
        if len(args.models) > 1 and not enabled:
            parser.error("Repeating --model requires --manager openrouter")
    if enabled and getattr(args, "control", None) == "scripted":
        parser.error("Scripted control assigns no decisions to OpenRouter")
    args.ledger = None
    try:
        limits = options(
            args, enabled, args.models if hasattr(args, "models") else [args.model]
        )
        if limits:
            from .study import check_protocol

            check_protocol(args.root)
            args.ledger = Budget(
                args.root, **limits, resume=getattr(args, "resume", False)
            )
        completed = args.run(args)
    except (Invalid, FileExistsError, FileNotFoundError) as exc:
        parser.error(str(exc))
    finally:
        if args.ledger:
            args.ledger.export()
            print(args.root + "/openrouter-usage.json")
    if completed is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
