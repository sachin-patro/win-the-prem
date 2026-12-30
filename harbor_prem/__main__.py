"""Run, resume or export a Harbor season, or evaluate the official Chelsea schedule."""

import argparse
import json
import os
import shutil
import sqlite3
import ssl
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from uuid import uuid4

from prem.brief import NOTEBOOK_RULES, REFERENCES, assignment, guide
from prem.football import require
from prem.league import HELD_OUT, PRESETS, Scenario
from prem.openrouter import Budget, add_options, options
from prem.runner import manifest, save

from .checkpoint import exclusive, load_checkpoint, save_checkpoint
from .protocol import Manager
from .results import collect, fingerprint, publish

HERE = Path(__file__).resolve().parent
HARBOR = ["uvx", "--from", "harbor==0.31.0", "harbor"]

# Keep the standalone task independent of unrelated files in the checkout.
TEMPLATE = (
    "task.toml",
    "instruction.md",
    "environment/Dockerfile",
    "environment/docker-compose.yaml",
    "environment/episode.Dockerfile",
    "environment/play.py",
    "solution/solve.sh",
    "tests/Dockerfile",
    "tests/docker-compose.yaml",
    "tests/test.sh",
)
NOTICES = ("LICENSE", "THIRD_PARTY_NOTICES.md")
ENGINE = (
    "__init__.py",
    "brief.py",
    "config.py",
    "decisions.py",
    "fc27.py",
    "fixtures.py",
    "football.py",
    "league.py",
    "market.py",
    "match.py",
    "model.py",
    "notebook.py",
    "numbers.py",
    "positions.py",
    "reference.py",
    "reports.py",
    "rosters.py",
    "runner.py",
    "trace.py",
)
SEASON_DATA = (
    "data/2026-27-ages.csv",
    "data/2026-27-fixtures.csv",
    "data/2026-27-gw16.csv",
    "data/fc27.csv",
    "data/positions.csv",
)
VERIFIER = (
    "scenarios.py",
    "study.py",
    "viewer.py",
    "web/archivo-LICENSE.txt",
    "web/archivo-ext.woff2",
    "web/archivo.woff2",
    "web/decisions.js",
    "web/match.js",
    "web/replay.css",
    "web/replay.html",
    "web/replay.js",
    "web/season.js",
)


def copy_files(source, destination, names):
    for name in names:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source / name, target)


def build(root, scenario, label):
    task = root / "win-the-prem"
    task.mkdir(parents=True)
    copy_files(HERE / "task", task, TEMPLATE)
    copy_files(HERE.parent, task, NOTICES)
    instruction = task / "instruction.md"
    instruction.write_text(
        instruction.read_text()
        .replace("{{assignment}}", assignment(scenario))
        .replace("{{notebook}}", NOTEBOOK_RULES)
    )
    for name in REFERENCES:
        (task / "environment" / name).write_text(guide(name, scenario.market))
    shared = ENGINE if scenario.roster == "simulated" else ENGINE + SEASON_DATA
    settings = dict(scenario=scenario.manifest()["settings"], label=label)
    for dest, main in (("environment", "episode.py"), ("tests", "verify.py")):
        folder = task / dest
        copy_files(HERE.parent, folder, NOTICES)
        copy_files(HERE.parent / "prem", folder / "prem", shared)
        (folder / "harbor_prem").mkdir()
        shutil.copy(HERE / "protocol.py", folder / "harbor_prem")
        shutil.copy(HERE / main, folder)
        save(folder / "settings.json", settings)
    copy_files(HERE.parent / "prem", task / "tests/prem", VERIFIER)
    return task


def configure_openrouter_tls(env):
    """Share the launcher's trust roots with uvx's potentially different Python."""
    if "SSL_CERT_FILE" in env or "SSL_CERT_DIR" in env:
        return
    paths = ssl.get_default_verify_paths()
    if paths.cafile:
        env["SSL_CERT_FILE"] = paths.cafile
    elif paths.capath:
        env["SSL_CERT_DIR"] = paths.capath
    else:
        # The launcher itself may be running in Harbor's Python environment,
        # where certifi is installed but OpenSSL has no default CA paths.
        try:
            import certifi
        except ImportError:
            return  # Leave platform trust discovery to the child interpreter.
        env["SSL_CERT_FILE"] = certifi.where()


def launch(args, root, task, index, trial, limits):
    print("Task", task, flush=True)
    cmd = [
        *HARBOR,
        "run",
        "--env",
        "docker",
        "-p",
        str(task),
        "--jobs-dir",
        str(root / "jobs"),
        "--job-name",
        trial["job"],
        "--max-retries",
        "0",
    ]
    if args.agent == "nop":
        cmd.extend(["-a", args.agent])
    else:
        agent = {
            "oracle": "OracleAgent",
            "codex": "SubscriptionAgent",
            "offline": "OfflineAgent",
            "openrouter": "OpenRouterAgent",
        }[args.agent]
        cmd.extend(["--agent", "harbor_prem.agent:" + agent])
        if args.agent == "openrouter":
            # Harbor parses the provider prefix for its own model metadata.
            cmd.extend(["-m", f"openrouter/{args.model}"])
        elif args.agent == "codex" and args.model:
            cmd.extend(["-m", args.model])
    env = dict(os.environ, PYTHONPATH=str(HERE.parent))
    for key in (
        "OPENAI_API_KEY",
        "CODEX_API_KEY",
        "PREM_API_KEY",
        "PREM_BASE_URL",
        "OPENROUTER_API_KEY",
        "PREM_OPENROUTER_CONFIG",
    ):
        env.pop(key, None)
    env["PREM_HARBOR_SESSION"] = json.dumps([str(root), index, trial["job"]])
    if limits:
        configure_openrouter_tls(env)
        env["OPENROUTER_API_KEY"] = os.environ["OPENROUTER_API_KEY"]
        env["PREM_OPENROUTER_CONFIG"] = json.dumps(
            dict(
                model=args.model,
                root=str(root),
                run_id=trial["candidate"],
                resume=True,
                **limits,
            )
        )
    subprocess.run(cmd, env=env, check=True)


def prepare(root, args, scenarios, label, limits):
    metadata = Manager(label, None).metadata
    manifests = [
        (manifest(sc, "model", metadata), manifest(sc, "adaptive", {}))
        for sc in scenarios
    ]
    tasks = []
    fingerprints = []
    for sc in scenarios:
        folder = root / f"seed-{sc.seed}"
        if args.resume:
            task = folder / "win-the-prem"
            with TemporaryDirectory() as tmp:
                current = build(Path(tmp), sc, label)
                require(
                    fingerprint(task) == fingerprint(current),
                    "Different Harbor task or settings",
                )
        else:
            task = build(folder, sc, label)
        tasks.append(task)
        fingerprints.append(fingerprint(task))
    host = [HERE / "agent.py", HERE / "checkpoint.py"]
    if args.agent in ("codex", "openrouter"):
        host.append(HERE.parent / "prem" / f"{args.agent}.py")
    plan = dict(
        version=1,
        host=[sha256(path.read_bytes()).hexdigest() for path in host],
        agent=args.agent,
        model=args.model,
        tasks=fingerprints,
        candidates=[a["run"] for a, _ in manifests],
        rates={k: v for k, v in (limits or {}).items() if k != "max_cost_usd"},
    )
    if args.resume:
        state = load_checkpoint(root)
        require(state["plan"] == plan, "Different Harbor plan. Use the original flags.")
    else:
        state = dict(
            plan=plan,
            id=uuid4().hex,
            trials=[
                dict(candidate=name, job=None, turns=[], verified=None, failure=None)
                for name in plan["candidates"]
            ],
        )
    budget = None
    if limits:
        budget = Budget(root, **limits, resume=args.resume)
        with budget.transaction() as db:
            if not args.resume:
                db.execute("CREATE TABLE harbor (id TEXT)")
                db.execute("INSERT INTO harbor VALUES (?)", (state["id"],))
            record = db.execute("SELECT id FROM harbor").fetchone()
            require(record and record[0] == state["id"], "Wrong Harbor ledger")
        state["limit_usd"] = limits["max_cost_usd"]
    return state, tasks, manifests, budget


def execute(root, args, scenarios, label, limits):
    # Validate the entire plan before spending anything. A launcher killed after
    # verification but before publication can adopt that exact job on resume.
    with exclusive(root / "agent.lock"):
        state, tasks, manifests, budget = prepare(root, args, scenarios, label, limits)
        result = collect(root, state, manifests, budget)
        save_checkpoint(root, state)
        publish(root, result)
    for index, task in enumerate(tasks):
        pair = result["pairs"][index]
        if "study" not in pair:
            with exclusive(root / "agent.lock"):
                state = load_checkpoint(root)
                trial = state["trials"][index]
                trial.update(job=uuid4().hex, failure=None)
                save_checkpoint(root, state)
            try:
                launch(args, root, task, index, trial, limits)
            finally:
                with exclusive(root / "agent.lock"):
                    state = load_checkpoint(root)
                    result = collect(root, state, manifests, budget)
                    save_checkpoint(root, state)
                    publish(root, result)
            pair = result["pairs"][index]
        if pair["status"] != "complete":
            if args.agent == "nop" and pair.get("no_submission"):
                print("No submission, as expected.")
                return
            raise SystemExit(f"Incomplete trial. {pair['exclusion']}")
        print("Replay", root / pair["study"] / "replay.html", flush=True)
    require(result["success"], "Ineligible Harbor evaluation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--agent",
        choices=["oracle", "nop", "offline", "codex", "openrouter"],
        default="oracle",
    )
    parser.add_argument("--club", default="CHE")
    parser.add_argument("--roster", choices=["2026-27", "simulated"], default="2026-27")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--preset", choices=PRESETS)
    parser.add_argument("--model")
    parser.add_argument(
        "--official",
        action="store_true",
        help="Run the three standard Chelsea 2026/27 seasons (1001–1003)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        help="Fresh run directory (default: unique under runs/harbor)",
    )
    parser.add_argument(
        "--resume", action="store_true", help="Continue the same plan in --root"
    )
    add_options(parser)
    parser.add_argument(
        "--build-only",
        action="store_true",
        help="Print a standalone task path without invoking Harbor",
    )
    args = parser.parse_args()
    if args.model and args.agent not in ("codex", "openrouter"):
        parser.error("--model requires --agent codex or openrouter")
    if args.resume and (not args.root or args.build_only or args.agent == "nop"):
        parser.error("--resume requires --root and a managed trial")
    if args.official and (
        args.build_only
        or args.agent == "nop"
        or args.seed is not None
        or args.preset not in (None, "standard")
        or args.club != "CHE"
        or args.roster != "2026-27"
    ):
        parser.error(
            "--official requires three standard CHE 2026-27 trials without --seed"
        )
    preset = args.preset or ("standard" if args.official else "smoke")
    seeds = (
        HELD_OUT[:3] if args.official else [args.seed if args.seed is not None else 1]
    )
    try:
        limits = options(
            args, args.agent == "openrouter" and not args.build_only, [args.model]
        )
        scenarios = [
            Scenario(club=args.club, seed=seed, preset=preset, roster=args.roster)
            for seed in seeds
        ]
        if args.root:
            root = args.root.resolve()
            if args.resume:
                require(
                    (root / "checkpoint.json").is_file(), "Missing Harbor checkpoint"
                )
            else:
                root.mkdir(mode=0o700, exist_ok=True, parents=True)
                require(
                    not any(root.iterdir()), "Use --resume or a fresh Harbor directory"
                )
        else:
            base = Path("runs/harbor").resolve()
            base.mkdir(exist_ok=True, parents=True)
            root = Path(mkdtemp(dir=base, prefix=f"{args.club}-{preset}-{args.agent}-"))
        if args.build_only:
            print(build(root, scenarios[0], "Harbor manager"))
            return
        label = {
            "oracle": "Oracle XI",
            "nop": "No manager",
            "offline": "Offline test",
            "codex": args.model or "Codex default",
            "openrouter": args.model,
        }[args.agent]
        print("Harbor run", root, flush=True)
        with exclusive(root / "launcher.lock"):
            execute(root, args, scenarios, label, limits)
    except KeyboardInterrupt:
        raise SystemExit(
            "Interrupted. Repeat with --resume and the printed --root."
        ) from None
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        KeyError,
        subprocess.CalledProcessError,
    ) as exc:
        raise SystemExit(f"Harbor error: {exc}") from None


if __name__ == "__main__":
    main()
