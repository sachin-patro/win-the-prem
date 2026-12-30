"""Paired comparisons. Never pool partial, smoke or mismatched runs."""

from collections import defaultdict
from functools import partial
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import mean

from . import VERSION
from .decisions import MAX_ATTEMPTS, AttemptsExhausted, decide, diagnostics
from .football import hold, require
from .match import observe, validate
from .model import Model
from .notebook import POLICY, Notebook, stamp
from .numbers import SquadNumbers
from .reference import REFERENCE
from .runner import ProviderFailure, manifest, read, run, save
from .scenarios import SIGNALS, branch, load


def check_protocol(root, scenario=None):
    # Do not overwrite a saved report (or start fresh paid calls on --resume)
    # when the original run used a different decision policy.
    root = Path(root)
    if (root / "report.json").is_file():
        saved = read(root / "report.json")
        expected = scenario.manifest() if scenario else None
        for pair in saved["pairs"]:
            path = root / pair["candidate"] / "manifest.json"
            if (
                pair.get("status") in ("not_started", "incomplete")
                and not path.exists()
            ):
                continue
            info = read(path)
            require(
                info["attempts"] == MAX_ATTEMPTS and info["engine"] == VERSION,
                "Earlier decision rules. Use a fresh results directory.",
            )
            require(
                info.get("reference") == REFERENCE,
                "Different reference manager. Use a fresh results directory.",
            )
            check_memory(info)
            if expected:
                require(
                    all(
                        info.get(k) == expected.get(k)
                        for k in (
                            "calendar",
                            "market",
                            "fixtures_sha256",
                            "seed_policy",
                        )
                    ),
                    "Different calendar, transfer market or seed policy. Use a fresh results directory.",
                )


def check_memory(info):
    if (
        info["manager"] in ("fake", "model", "codex", "openrouter")
        and info["settings"]["control"] != "scripted"
    ):
        require(
            info["controller"].get("memory") == POLICY,
            "Different manager memory policy. Use a fresh results directory.",
        )


def first_pass(r):
    rate = r["first_attempt_validity"]
    return (
        "—"
        if rate is None
        else f"{r['first_attempt_valid']}/{r['assigned_decisions']} ({rate:.1%})"
    )


def interval(groups):
    # Resample complete seed clusters to preserve cross-club dependence.
    if len(groups) < 2:
        return None
    rng = Random(42)
    values = list(groups.values())
    samples = sorted(
        sum(map(sum, s)) / sum(map(len, s))
        for s in (rng.choices(values, k=len(values)) for _ in range(5000))
    )
    return [round(samples[i], 2) for i in (125, 4874)]


def paired(root, pairs):
    root = Path(root)
    manifests = []
    for pair in pairs:
        infos = [read(root / folder / "manifest.json") for folder in pair]
        require([i["run"] for i in infos] == list(pair), "Manifest in wrong directory")
        manifests.append(infos)
    return summarize(root, manifests)


def summarize(root, manifests, *, planned=False):
    """Score only matched seasons. Missing artifacts are allowed during evaluation."""
    return summarize_trials(manifests, lambda a, b: trial_result(root, a, b, planned))


def summarize_trials(manifests, load_pair):
    """Apply the same pairing and eligibility rules across separate trial roots."""
    groups = defaultdict(list)
    results = []
    seen = set()
    frozen = None
    for a, b in manifests:
        require(
            a.keys() == b.keys()
            and all(a[k] == b[k] for k in a.keys() - {"run", "manager", "controller"})
            and b["manager"] == "adaptive"
            and not b["controller"],
            "Unpaired comparison",
        )
        check_memory(a)
        sc = a["settings"]
        key = sc["club"], sc["seed"]
        require(key not in seen, "Duplicate pair")
        seen.add(key)
        conditions = {**a, "run": None, "settings": dict(sc, club=None, seed=None)}
        require(
            frozen is None or frozen == conditions, "Comparison varies frozen settings"
        )
        frozen = conditions
        require(
            a["attempts"] == MAX_ATTEMPTS
            and a["engine"] == VERSION
            and a.get("reference") == REFERENCE,
            "Use the saved report for legacy results",
        )
        pair = load_pair(a, b)
        if pair["eligible"]:
            groups[sc["seed"]].append(pair["delta"])
        results.append(pair)

    require(results, "Need at least one pair")
    values = [v for group in groups.values() for v in group]
    completed = sum(p["status"] == "complete" for p in results)
    total = len(results)
    eligible = len(values) == total
    required = frozen["weeks"] == 38 and frozen["settings"]["control"] != "scripted"
    return dict(
        manager=frozen["manager"],
        model=frozen["controller"].get("model"),
        preset=frozen["settings"]["preset"],
        pairs=results,
        planned=total,
        completed=completed,
        completion=completed / total,
        n=len(values),
        eligible=eligible,
        score_required=required,
        success=eligible if required else completed == total,
        mean=round(mean(values), 3) if eligible else None,
        ci95=interval(groups) if eligible else None,
    )


def trial_result(root, candidate, baseline, planned):
    sc = candidate["settings"]
    saved = []
    status = "not_started"
    for info in (candidate, baseline):
        if root is None and planned:  # No verified artifacts yet.
            saved.append(None)
            continue
        folder = root / info["run"]
        if planned and folder.exists():
            require(read(folder / "manifest.json") == info, "Incompatible run")
            status = "incomplete"
        path = folder / "result.json"
        result = read(path) if not planned or path.exists() else None
        if result is not None:
            status = "incomplete"
            require(result["run"] == info["run"], "Result does not match manifest")
        saved.append(result)
    c, d = saved
    # A requested reflection can fail after the football result is final.
    failure = (c and c["failure"]) or (d and d["failure"])
    if c and d and c["complete"] and d["complete"]:
        status = "complete"
    delta = exclusion = None
    if status == "not_started":
        exclusion = "Not started"
    elif status == "incomplete":
        exclusion = failure or "Incomplete pair"
    elif not c["assigned_decisions"]:
        exclusion = "No decisions were assigned to the candidate."
    elif candidate["weeks"] == c["record"]["p"] == d["record"]["p"] == 38:
        delta = c["record"]["pts"] - d["record"]["pts"]
    elif candidate["weeks"] == 38:
        exclusion = "Both managers must play 38 matches."
    return dict(
        club=sc["club"],
        seed=sc["seed"],
        candidate=candidate["run"],
        baseline=baseline["run"],
        status=status,
        failure=failure,
        eligible=delta is not None,
        delta=delta,
        exclusion=exclusion,
        record=c["record"] if c else None,
        diagnostics={
            key: c[key]
            for key in (
                "assigned_decisions",
                "accepted_decisions",
                "first_attempt_valid",
                "first_attempt_validity",
                "attempts",
                "invalid",
                "calls",
                "tokens",
                "cost",
                "reserved",
                "unconfirmed_calls",
                "latency_ms",
                "failure_type",
            )
            if key in c
        }
        if c
        else None,
    )


def report(root, pairs):
    root = Path(root)
    return write_report(root, paired(root, pairs))


def failure_text(pair):
    return (pair["failure"] or "—").replace("|", r"\|").replace("\n", " ")


def write_report(root, result):
    details = []
    schedule = []
    if result["planned"] > 1 or not result["completed"]:
        schedule = [
            "|Club|Seed|Status|Played|Δ pts|Failure|",
            "|---|---:|---|---:|---:|---|",
        ]
    for pair in result["pairs"]:
        status = pair["status"].replace("_", " ").capitalize()
        if schedule:
            played = pair["record"]["p"] if pair["record"] else "—"
            score = f"{pair['delta']:+}" if pair["eligible"] else "—"
            schedule.append(
                f"|{pair['club']}|{pair['seed']}|{status}|{played}|{score}|{failure_text(pair)}|"
            )
        if pair["status"] == "not_started":
            continue
        delta = f"Δ {pair['delta']:+}" if pair["eligible"] else "unscored"
        details.extend(
            [f"## {pair['club']} · seed {pair['seed']} · {status} · {delta}", ""]
        )
        if pair["exclusion"]:
            details.extend(["**Unscored.** " + pair["exclusion"], ""])
        elif pair["failure"]:
            details.extend(["**Failure after full time.** " + pair["failure"], ""])
        for label in ("candidate", "baseline"):
            folder = pair[label]
            path = root / folder / "result.json"
            if not path.exists():
                continue
            r = read(path)
            stats = r["record"]
            name = folder.split("-")[-2]
            usage = f"{r['calls']} model calls · {r['tokens']} tokens"
            if {"reserved", "unconfirmed_calls", "latency_ms"} <= r.keys() and r[
                "cost"
            ] is not None:
                name = read(root / folder / "manifest.json")["controller"]["model"]
                usage += (
                    f" · USD {r['cost']:.9f} reported · USD {r['reserved']:.9f} reserved"
                    f" · {r['unconfirmed_calls']} unconfirmed · {r['latency_ms'] / 1000:.2f}s"
                )
            else:
                usage += (
                    f" · cost {r['cost'] if r['cost'] is not None else 'unreported'}"
                )
            details.extend(
                [
                    f"### {label.title()} · {name}",
                    "",
                    f"{stats['p']} played · rank {stats['rank']} · {stats['pts']} pts · {stats['gd']:+} GD · "
                    f"{stats['w']}W {stats['d']}D {stats['l']}L · £{r['spend']}m net spend",
                    "",
                    f"{r['decisions']} committed decisions · {r['attempts']} manager attempts · {r['invalid']} rejected · "
                    f"valid on first attempt {first_pass(r)} · {usage}",
                    "",
                    "Completed" if r["complete"] else f"Incomplete — {r['failure']}",
                    "",
                    " · ".join(
                        f"[{n}]({folder}/{n})"
                        for n in (
                            "manifest.json",
                            "decisions.jsonl",
                            "matches.jsonl",
                            "result.json",
                            "trace.jsonl",
                        )
                    ),
                    "",
                    "|Rank|Club|P|W|D|L|GF|GA|GD|Pts|",
                    "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
                ]
            )
            for row in r["table"]:
                details.append(
                    "|"
                    + "|".join(
                        str(row[k]) for k in "rank club p w d l gf ga gd pts".split()
                    )
                    + "|"
                )
            details.append("")
    save(root / "report.json", result)
    manager = result["model"] or result["manager"].title()
    title = f"# {manager} vs adaptive · {result['preset']}"
    total = result["planned"]
    headline = f"{result['completed']}/{total} pairs completed · {result['n']}/{total} eligible for scoring"
    if result["eligible"]:
        metric = f"Mean points above adaptive **{result['mean']:+g}**"
        uncertainty = (
            f"95% paired bootstrap interval {result['ci95']}"
            if result["ci95"]
            else "Interval unavailable with fewer than two eligible seeds"
        )
        metric += "\n\n" + uncertainty
    elif not result["score_required"]:
        metric = "Unscored evaluation. Scoring requires 38 matches and assigned candidate decisions."
    else:
        metric = "Aggregate withheld until every planned pair qualifies."
    (root / "report.md").write_text(
        "\n".join([title, "", headline, "", metric, "", *schedule, "", *details])
    )
    return result


def controller(manager, model, budget=None, run_id=None):
    if manager == "openrouter":
        from .openrouter import OpenRouter

        return OpenRouter(model, budget, run_id)
    if manager == "codex":
        from .codex import Codex

        return Codex(model)
    if manager == "fake":
        return Model()
    if manager == "model":
        require(model and model != "offline", "Set an explicit --model")
        return Model(model)
    return None


def evaluate(root, scenarios, manager, model=None, resume=False, *, budget=None):
    return batch(root, scenarios, manager, [model], budget, resume)[model]


def compare(root, scenarios, models, budget, resume):
    reports = batch(root, scenarios, "openrouter", models, budget, resume)
    return all(r["success"] for r in reports.values())


def check_schedule(path, rows, resume):
    """Ordered run IDs bind both sides to their scenario, policy and model."""
    if not path.exists():
        return
    require(resume, "Evaluation already exists. Use --resume or a fresh directory.")
    saved = read(path)
    previous = saved["pairs"] if isinstance(saved, dict) else saved

    def identity(pair):
        return pair.get("model"), pair["candidate"], pair["baseline"]

    require(
        list(map(identity, previous)) == list(map(identity, rows)),
        "Different evaluation plan. Use the original models and scenarios or a fresh directory.",
    )
    for old, new in zip(previous, rows, strict=True):
        require(
            (not old.get("diagnostics") or new["diagnostics"])
            and (old.get("status") != "complete" or new["status"] == "complete"),
            "Missing saved result. Restore the original run directory.",
        )


def run_pair(folder, sc, pair, manager, model, budget, resume):
    for label, kind in (("baseline", "adaptive"), ("candidate", manager)):
        path = folder / pair[label]
        saved = path / "result.json"
        if saved.exists() and read(saved)["complete"]:
            continue
        policy = controller(kind, model, budget)
        r = run(sc, kind, policy, folder, resume and path.exists())
        require(r["run"] == pair[label], "Run differs from evaluation plan")
        if r["failure"] or not r["complete"]:
            break


def batch(root, scenarios, manager, models, budget, resume):
    root = Path(root)
    scenarios = list(scenarios)
    require(
        scenarios and models and len(set(models)) == len(models),
        "Invalid evaluation plan",
    )
    multiple = len(models) > 1
    other = "report.json" if multiple else "comparison.json"
    require(
        not (root / other).exists(), "Different evaluation plan. Use a fresh directory."
    )
    folders = {}
    plans = {}
    reports = {}
    # Preflight every model before writing anything or calling a manager. Rebuild
    # from run artifacts so a resume never publishes a shorter prefix.
    for model in models:
        folder = (
            root / ("model-" + sha256(model.encode()).hexdigest()[:12])
            if multiple
            else root
        )
        folders[model] = folder
        check_protocol(folder, scenarios[0])
        policy = controller(manager, model, budget)
        if hasattr(policy, "set_scenario"):
            # The prompt explains the transfer market, which every season shares.
            policy.set_scenario(scenarios[0])
        metadata = getattr(policy, "metadata", {})
        plans[model] = [
            (
                manifest(sc, manager, metadata if sc.control != "scripted" else {}),
                manifest(sc, "adaptive", {}),
            )
            for sc in scenarios
        ]
        result = summarize(folder, plans[model], planned=True)
        check_schedule(folder / "report.json", result["pairs"], resume)
        if not resume:
            require(
                all(p["status"] == "not_started" for p in result["pairs"]),
                "Run already exists. Use --resume or a fresh directory.",
            )
        reports[model] = result
    if multiple:
        check_schedule(
            root / "comparison.json",
            [
                dict(model=model, **p)
                for model, r in reports.items()
                for p in r["pairs"]
            ],
            resume,
        )
    for model, result in reports.items():
        folders[model].mkdir(parents=True, exist_ok=True)
        write_report(folders[model], result)
    if multiple:
        write_comparison(root, folders, reports, budget)

    for model, folder in folders.items():
        if multiple:
            print(model, flush=True)
        for index, sc in enumerate(scenarios):
            pair = reports[model]["pairs"][index]
            # Leave completed seasons (including failed optional reflections)
            # untouched. Only unfinished football needs more calls on resume.
            if pair["status"] == "complete":
                continue
            try:
                run_pair(folder, sc, pair, manager, model, budget, resume)
            finally:
                result = summarize(folder, plans[model], planned=True)
                reports[model] = write_report(folder, result)
                if multiple:
                    write_comparison(root, folders, reports, budget)
            pair = result["pairs"][index]
            outcome = (
                f"{pair['delta']:+} points above adaptive"
                if pair["eligible"]
                else pair["status"]
            )
            print(sc.club, sc.seed, outcome, flush=True)
            if pair["failure"] or pair["status"] != "complete":
                print(pair["failure"] or "Incomplete pair")
                stats = pair["diagnostics"] or {}
                if (
                    pair["status"] != "complete"
                    and stats.get("failure_type") == "attempts_exhausted"
                ):
                    # An exhausted episode stays closed, so this model can no
                    # longer qualify. Spend nothing more on it and move on.
                    break
                # Outages and budget stops can be resumed and may hit any model.
                return reports
    return reports


def touch_study(root, manager="adaptive", model=None, count=100, *, budget=None):
    require(count > 0, "Need at least one continuation")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    combined = {}
    for name, signal in SIGNALS.items():
        snapshot = load(name)
        obs = observe(snapshot)
        policy = controller(manager, model, budget, f"touchline/{model}/{name}")
        errors = []
        book = Notebook()
        try:
            action, _ = decide(
                obs,
                partial(book.consult, policy, stamp(1, 1, obs)) if policy else None,
                lambda a, state=snapshot: validate(state, 0, a),
                SquadNumbers(),
                errors=errors,
            )
        except (ProviderFailure, AttemptsExhausted) as e:
            combined[name] = dict(
                manager=manager,
                controller=getattr(policy, "metadata", {}),
                complete=False,
                failure=str(e),
                failure_type="provider"
                if isinstance(e, ProviderFailure)
                else "attempts_exhausted",
                notebook=book.events,
                usage=policy.usage,
                errors=errors,
                **diagnostics(0, 0, len(errors), bool(errors)),
            )
            print(str(e))
            break
        rows = []
        example = None
        for seed in range(count):
            pair = [branch(snapshot, choice, seed) for choice in (action, hold(obs))]
            if not example or (
                example["candidate"]["score"] == example["baseline"]["score"]
                and pair[0]["score"] != pair[1]["score"]
            ):
                example = dict(seed=seed, candidate=pair[0], baseline=pair[1])
            rows.append(
                dict(
                    seed=seed,
                    points=[r["points"] for r in pair],
                    signal=[r[signal] for r in pair],
                )
            )
        averages = {
            k: [round(mean(r[k][t] for r in rows), 3) for t in range(2)]
            for k in ("signal", "points")
        }
        combined[name] = dict(
            manager=manager,
            controller=getattr(policy, "metadata", {}),
            action=action,
            errors=errors,
            complete=True,
            **diagnostics(
                int(policy is not None),
                int(policy is not None and not errors),
                len(errors),
            ),
            usage=getattr(policy, "usage", {}),
            metric=signal,
            means=averages,
            rows=rows,
            example_seed=example["seed"],
        )
        if book.events:
            example["candidate"]["decisions"][0]["notebook"] = book.events
        save(root / f"{name}.json", example)
        print(name, signal, averages)
    save(root / "touchline.json", combined)
    return combined


def write_comparison(root, folders, reports, budget):
    rows = []
    lines = [
        "# OpenRouter comparison",
        "",
        "Each model manages the same club and seeds in separate simulations.",
        "Only models with every pair eligible receive a mean points difference against adaptive.",
        "",
        "|Model|Completed|Eligible|Mean Δ pts|95% interval|Model rank|",
        "|---|---:|---:|---:|---|---:|",
    ]
    details = [
        "",
        "## Individual seasons",
        "",
        "|Model|Club|Seed|Status|Pts|League rank|Δ pts|Attempts|First try|Calls|Tokens|USD|Reserved USD|Time (s)|Failure|",
        "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    # Never rank a model against a subset chosen by which trials finished.
    rankable = all(r["eligible"] for r in reports.values())
    for model, result in reports.items():
        rank = None
        if rankable:
            rank = 1 + sum(r["mean"] > result["mean"] for r in reports.values())
        link = f"{folders[model].name}/report.md"
        name = f"[{model}]({link})"
        total = result["planned"]
        score = f"{result['mean']:+g}" if result["eligible"] else "—"
        lines.append(
            f"|{name}|{result['completed']}/{total}|{result['n']}/{total}|{score}|{result['ci95'] or '—'}|{rank or '—'}|"
        )
        summary = {k: v for k, v in result.items() if k != "pairs"}
        summary["model_rank"] = rank
        for pair in result["pairs"]:
            usage = budget.usage(pair["candidate"])
            rows.append(
                dict(model=model, report=link, **pair, usage=usage, summary=summary)
            )
            record = pair["record"]
            stats = pair["diagnostics"]
            status = pair["status"].replace("_", " ")
            delta = f"{pair['delta']:+}" if pair["eligible"] else "—"
            football = f"{record['pts']}|{record['rank']}" if record else "—|—"
            attempts = f"{stats['attempts']}|{first_pass(stats)}" if stats else "—|—"
            details.append(
                f"|{name}|{pair['club']}|{pair['seed']}|{status}|{football}|{delta}|{attempts}|"
                f"{usage['calls']}|{usage['tokens']}|{usage['cost']:.9f}|{usage['reserved']:.9f}|"
                f"{usage['latency_ms'] / 1000:.2f}|{failure_text(pair)}|"
            )
    save(root / "comparison.json", rows)
    (root / "comparison.md").write_text("\n".join(lines + details) + "\n")
