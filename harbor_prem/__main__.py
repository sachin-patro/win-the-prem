"""Build a self-contained Harbor task from a frozen copy of this checkout."""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import mkdtemp

from prem.brief import NOTEBOOK_RULES, REFERENCES, assignment, guide
from prem.football import Invalid
from prem.league import PRESETS, Scenario
from prem.openrouter import add_options, options
from prem.runner import read, save

HERE = Path(__file__).resolve().parent
HARBOR = ["uvx", "--from", "harbor==0.31.0", "harbor"]


def build(root, scenario, label):
    task = root / "win-the-prem"
    shutil.copytree(HERE / "task", task, ignore=shutil.ignore_patterns("__pycache__"))
    instruction = task / "instruction.md"
    instruction.write_text(
        instruction.read_text()
        .replace("{{assignment}}", assignment(scenario))
        .replace("{{notebook}}", NOTEBOOK_RULES)
    )
    for name in REFERENCES:
        (task / "environment" / name).write_text(guide(name, scenario.market))
    for dest, main in (("environment", "episode.py"), ("tests", "verify.py")):
        folder = task / dest
        shutil.copytree(
            HERE.parent / "prem",
            folder / "prem",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (folder / "harbor_prem").mkdir()
        shutil.copy(HERE / "protocol.py", folder / "harbor_prem")
        shutil.copy(HERE / main, folder)
        save(
            folder / "settings.json",
            dict(scenario=scenario.manifest()["settings"], label=label),
        )
    return task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--agent",
        choices=["oracle", "nop", "offline", "codex", "openrouter"],
        default="oracle",
    )
    parser.add_argument("--club", default="CHE")
    parser.add_argument("--roster", choices=["2026-27", "simulated"], default="2026-27")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--preset", choices=PRESETS, default="smoke")
    parser.add_argument("--model")
    add_options(parser)
    parser.add_argument(
        "--build-only",
        action="store_true",
        help="Print a standalone task path without invoking Harbor",
    )
    args = parser.parse_args()
    if args.model and args.agent not in ("codex", "openrouter"):
        parser.error("--model requires --agent codex or openrouter")
    try:
        limits = options(
            args, args.agent == "openrouter" and not args.build_only, [args.model]
        )
    except Invalid as exc:
        parser.error(str(exc))
    scenario = Scenario(
        club=args.club, seed=args.seed, preset=args.preset, roster=args.roster
    )
    base = Path("runs/harbor").resolve()
    base.mkdir(exist_ok=True, parents=True)
    root = Path(mkdtemp(dir=base, prefix=f"{args.club}-{args.preset}-{args.agent}-"))
    label = {
        "oracle": "Oracle XI",
        "nop": "No manager",
        "offline": "Offline test",
        "codex": args.model or "Codex default",
        "openrouter": args.model,
    }[args.agent]
    if args.build_only:
        print(build(root, scenario, "Harbor manager"))
        return
    task = build(root, scenario, label)
    print("Task", task, flush=True)
    jobs = root / "jobs"
    cmd = [*HARBOR, "run", "--env", "docker", "-p", str(task), "--jobs-dir", str(jobs)]
    if args.agent in ("oracle", "nop"):
        cmd.extend(["-a", args.agent])
    else:
        agent = {
            "codex": "SubscriptionAgent",
            "offline": "OfflineAgent",
            "openrouter": "OpenRouterAgent",
        }[args.agent]
        cmd.extend(["--agent", "harbor_prem.agent:" + agent])
        if args.agent == "codex" and args.model:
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
    if limits:
        env["OPENROUTER_API_KEY"] = os.environ["OPENROUTER_API_KEY"]
        env["PREM_OPENROUTER_CONFIG"] = json.dumps(
            dict(model=args.model, root=str(root), **limits)
        )
    subprocess.run(cmd, env=env, check=True)
    # Harbor may exit successfully even when a trial had an exception.
    result = next(jobs.glob("*/result.json"), None)
    if not result:
        raise SystemExit(f"Missing Harbor job result under {jobs}")
    stats = read(result)["stats"]
    if stats["n_errored_trials"] or stats["n_completed_trials"] != 1:
        raise SystemExit(f"Harbor trial failed. See {result.parent / 'job.log'}")
    reward = next(jobs.glob("*/*/verifier/reward.json"), None)
    if not reward:
        raise SystemExit(f"Missing verifier reward under {jobs}")
    if not read(reward)["completed"]:
        if args.agent == "nop":
            print("No submission, as expected.")
            return
        study = reward.parent / "study"
        if (study / "report.json").exists():
            reason = read(study / "report.json")["pairs"][0]["exclusion"]
            raise SystemExit(f"Incomplete trial. {reason} See {study / 'report.md'}")
        raise SystemExit(f"Verifier rejected the run. See {reward.parent}")
    print("Replay", reward.parent / "study/replay.html")


if __name__ == "__main__":
    main()
