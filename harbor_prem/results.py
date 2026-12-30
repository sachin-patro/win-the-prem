"""Read one exact Harbor job per season. Never score the host checkpoint."""

from hashlib import sha256
from json import JSONDecodeError

from prem.football import require
from prem.runner import lines, read, save
from prem.study import failure_text, summarize, summarize_trials, trial_result

from .checkpoint import digest


def fingerprint(folder):
    return digest(
        {
            str(path.relative_to(folder)): sha256(path.read_bytes()).hexdigest()
            for path in sorted(folder.rglob("*"))
            if path.is_file() and path.name != ".DS_Store"
        }
    )


def outcome(root, trial, candidate, baseline):
    pair = trial_result(None, candidate, baseline, planned=True)
    if not trial["job"]:
        return pair
    job = root / "jobs" / trial["job"]

    def incomplete(reason):
        require(not trial["verified"], "Missing or changed verified Harbor job")
        failure = trial["failure"] or reason
        return dict(pair, status="incomplete", failure=failure, exclusion=failure)

    if not (job / "result.json").is_file():
        return incomplete(f"Missing Harbor job result under {job}")
    try:
        stats = read(job / "result.json")["stats"]
    except JSONDecodeError:
        # Harbor writes progress in place. The launcher may have been killed
        # mid-write, even if every reply is already safely on the host.
        return incomplete(f"Interrupted Harbor job under {job}")
    if stats["n_errored_trials"] or stats["n_completed_trials"] != 1:
        return incomplete(f"Harbor trial failed. See {job / 'job.log'}")
    rewards = list(job.glob("*/verifier/reward.json"))
    if len(rewards) != 1:
        return incomplete(f"Expected one verifier reward under {job}")
    reward = read(rewards[0])
    study = rewards[0].parent / "study"
    attempts = study.parents[1] / "artifacts/episode/attempts.jsonl"
    if not (study / "report.json").is_file():
        rejected = incomplete(f"Verifier rejected the run. See {study.parent}")
        if (
            reward == {"completed": 0}
            and attempts.is_file()
            and not attempts.stat().st_size
        ):
            rejected["no_submission"] = True
        return rejected

    # Bind the replay to this exact schedule, model, and submitted packet stream.
    require(
        list(lines(attempts)) == [t["packet"] for t in trial["turns"]],
        "Verifier evidence differs from the Harbor checkpoint",
    )
    for info in (candidate, baseline):
        folder = study / info["run"]
        require(read(folder / "manifest.json") == info, "Wrong Harbor trial manifest")
    report = summarize(study, [(candidate, baseline)])
    require(report == read(study / "report.json"), "Inconsistent verifier report")
    pair = report["pairs"][0]
    expected = dict(completed=int(report["success"]))
    if pair["eligible"]:
        expected["points_above_adaptive"] = pair["delta"]
    require(reward == expected, "Inconsistent verifier reward")
    require(
        report["success"]
        or pair["diagnostics"]["failure_type"] == "attempts_exhausted",
        "Unexpected incomplete verifier report",
    )
    if report["success"]:
        require((study / "replay.html").is_file(), "Missing verified replay")
    stamp = fingerprint(study)
    require(trial["verified"] in (None, stamp), "Changed verified Harbor study")
    trial["verified"] = stamp
    return dict(pair, study=str(study.relative_to(root)))


def collect(root, state, manifests, budget):
    trials = {t["candidate"]: t for t in state["trials"]}

    def load(candidate, baseline):
        trial = trials[candidate["run"]]
        pair = outcome(root, trial, candidate, baseline)
        turns = trial["turns"]
        last = turns[-1]["packet"] if turns else {}
        if budget:
            usage = budget.usage(candidate["run"])
            require(
                usage["calls"] >= max(trial.get("calls", 0), last.get("calls", 0)),
                "Missing OpenRouter calls",
            )
            trial["calls"] = usage["calls"]
        else:
            usage = dict(
                calls=last.get("calls", 0),
                tokens=last.get("tokens", 0),
                cost=None if state["plan"]["agent"] == "codex" else 0,
                reserved=0,
            )
        return dict(pair, turns=len(turns), usage=usage, job=trial["job"])

    result = summarize_trials(manifests, load)
    result["agent"] = state["plan"]["agent"]
    if budget:
        budget.export()
        ledger = read(root / "openrouter-usage.json")
        result.update(usage=ledger["totals"], limit_usd=ledger["limit_usd"])
    return result


def publish(root, result):
    save(root / "report.json", result)
    total = result["planned"]
    headline = f"{result['completed']}/{total} pairs completed · {result['n']}/{total} eligible"
    score = (
        "Aggregate withheld until every pair qualifies."
        if result["score_required"]
        else "Unscored check."
    )
    if result["eligible"]:
        score = f"Mean points above adaptive {result['mean']:+g}"
        if result["ci95"]:
            score += f" · 95% paired bootstrap interval {result['ci95']}"
    summary = [headline, score]
    if "limit_usd" in result:
        usage = result["usage"]
        summary.append(
            f"USD {usage['cost']:.9f} reported · {usage['reserved']:.9f} reserved · {result['limit_usd']:g} limit"
        )
    rows = [
        "|Club|Seed|Status|Turns|Δ pts|Calls|Tokens|USD|Reserved USD|Failure|",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for pair in result["pairs"]:
        status = pair["status"].replace("_", " ")
        if "study" in pair:
            status = f"[{status}]({pair['study']}/report.md)"
        usage = pair["usage"]
        delta = f"{pair['delta']:+}" if pair["eligible"] else "—"
        cost = "unreported" if usage["cost"] is None else f"{usage['cost']:.9f}"
        rows.append(
            f"|{pair['club']}|{pair['seed']}|{status}|{pair['turns']}|{delta}|"
            f"{usage['calls']}|{usage['tokens']}|{cost}|{usage['reserved']:.9f}|{failure_text(pair)}|"
        )
    title = f"# {result['model']} vs adaptive · {result['preset']}"
    path = root / "report.md"
    path.write_text("\n\n".join([title, *summary, "\n".join(rows)]) + "\n")
    print(*summary, path, sep="\n", flush=True)
