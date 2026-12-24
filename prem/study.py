"""Paired comparisons. Never pool partial, smoke or mismatched runs."""

from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean

from .football import hold, require
from .match import observe, validate
from .model import Model
from .numbers import SquadNumbers
from .runner import ProviderFailure, decide, read, run, save
from .scenarios import SIGNALS, branch, load

MIN_DECISION_PERCENT = 95


def decision_coverage(result, control):
    """Count assigned decisions, never attempts or deliberately delegated stops."""
    if control == "scripted":
        assigned = 0
    elif control == "prematch":
        assigned = result["record"]["p"]
    else:
        assigned = result["decisions"]
    accepted = assigned - result["fallbacks"]
    return dict(
        assigned=assigned,
        accepted=accepted,
        minimum_percent=MIN_DECISION_PERCENT,
        passed=assigned > 0 and 100 * accepted >= MIN_DECISION_PERCENT * assigned,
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
    groups = defaultdict(list)
    results = []
    seen = set()
    frozen = None
    for candidate, baseline in pairs:
        a, b = [read(root / x / "manifest.json") for x in (candidate, baseline)]
        require(
            all(a[k] == b[k] for k in a.keys() - {"run", "manager", "controller"})
            and b["manager"] == "adaptive"
            and not b["controller"],
            "Unpaired comparison",
        )
        sc = a["settings"]
        key = sc["club"], sc["seed"]
        require(key not in seen, "Duplicate pair")
        seen.add(key)
        conditions = {**a, "run": None, "settings": dict(sc, club=None, seed=None)}
        require(
            frozen is None or frozen == conditions, "Comparison varies frozen settings"
        )
        frozen = conditions
        c, d = [read(root / x / "result.json") for x in (candidate, baseline)]
        require(
            all(
                result["run"] == info["run"] == folder
                for result, info, folder in ((c, a, candidate), (d, b, baseline))
            ),
            "Result does not match manifest",
        )
        delta = None
        coverage = decision_coverage(c, sc["control"])
        exclusion = None
        if c["complete"] and not coverage["passed"]:
            exclusion = (
                f"Only {coverage['accepted']} of {coverage['assigned']} assigned decisions "
                f"were accepted. At least {MIN_DECISION_PERCENT}% are required."
                if coverage["assigned"]
                else "No decisions were assigned to the candidate."
            )
        if (
            coverage["passed"]
            and c["complete"]
            and d["complete"]
            and a["weeks"] == c["record"]["p"] == d["record"]["p"] == 38
        ):
            delta = c["record"]["pts"] - d["record"]["pts"]
            groups[sc["seed"]].append(delta)
        results.append(
            dict(
                club=sc["club"],
                seed=sc["seed"],
                candidate=candidate,
                baseline=baseline,
                delta=delta,
                coverage=coverage,
                exclusion=exclusion,
            )
        )
    values = [v for group in groups.values() for v in group]
    return dict(
        manager=frozen["manager"],
        preset=frozen["settings"]["preset"],
        pairs=results,
        n=len(values),
        mean=round(mean(values), 3) if values else None,
        ci95=interval(groups),
    )


def report(root, pairs):
    root = Path(root)
    result = paired(root, pairs)
    completed = 0
    details = []
    for pair in result["pairs"]:
        details.extend(
            [
                f"## {pair['club']} · seed {pair['seed']} · Δ {pair['delta'] if pair['delta'] is not None else 'unscored'}",
                "",
            ]
        )
        if pair["exclusion"]:
            details.extend(["**Ineligible.** " + pair["exclusion"], ""])
        for label in ("candidate", "baseline"):
            folder = pair[label]
            r = read(root / folder / "result.json")
            completed += int(label == "candidate" and r["complete"])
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
                    f"{stats['w']}W {stats['d']}D {stats['l']}L · £{r['spend']}m spent",
                    "",
                    f"{r['decisions']} decisions · {r['invalid']} invalid · {r['fallbacks']} fallbacks · "
                    f"{usage}",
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
    result["completion"] = completed / len(result["pairs"])
    save(root / "report.json", result)
    title = f"# {result['manager'].title()} vs adaptive · {result['preset']}"
    headline = f"{result['n']} scored {'pair' if result['n'] == 1 else 'pairs'} · {completed}/{len(pairs)} candidate runs completed"
    metric = (
        f"Mean points above adaptive **{result['mean']:+g}**"
        if result["n"]
        else "No eligible full seasons"
    )
    uncertainty = (
        f"95% paired bootstrap interval {result['ci95']}"
        if result["ci95"]
        else "Interval unavailable with fewer than two eligible seeds"
    )
    (root / "report.md").write_text(
        "\n".join([title, "", headline, "", metric, "", uncertainty, "", *details])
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
    pairs = []
    for sc in scenarios:
        ids = []
        for kind in ("adaptive", manager):
            policy = controller(kind, model, budget)
            if resume:
                from .runner import manifest

                info = manifest(
                    sc,
                    kind,
                    getattr(policy, "metadata", {}) if sc.control != "scripted" else {},
                )
                if (Path(root) / info["run"] / "manifest.json").exists():
                    r = run(sc, kind, policy, root, True)
                    ids.append(r["run"])
                    continue
            r = run(sc, kind, policy, root)
            ids.append(r["run"])
        pairs.append(ids[::-1])
        result = report(root, pairs)
        print(
            sc.club,
            sc.seed,
            "points above adaptive",
            result["pairs"][-1]["delta"],
            flush=True,
        )
        if r["failure"]:
            print(r["failure"])
            break
    return result


def touch_study(root, manager="adaptive", model=None, count=100, *, budget=None):
    require(count > 0, "Need at least one continuation")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    combined = {}
    for name, signal in SIGNALS.items():
        snapshot = load(name)
        obs = observe(snapshot)
        policy = controller(manager, model, budget, f"touchline/{model}/{name}")
        try:
            action, _, errors, fallback = decide(
                obs,
                policy,
                lambda a, state=snapshot: validate(state, 0, a),
                SquadNumbers(),
            )
        except ProviderFailure as e:
            combined[name] = dict(failure=str(e), usage=policy.usage)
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
            fallback=fallback,
            usage=getattr(policy, "usage", {}),
            metric=signal,
            means=averages,
            rows=rows,
            example_seed=example["seed"],
        )
        save(root / f"{name}.json", example)
        print(name, signal, averages)
    save(root / "touchline.json", combined)
    return combined


def compare(root, scenarios, models, budget, resume):
    """Keep the standard paired reports independent, with a shared spending limit."""
    from hashlib import sha256

    root = Path(root)
    rows = []
    lines = [
        "# OpenRouter comparison",
        "",
        "Each model manages the same club and seeds in separate simulations.",
        "Δ pts measures points above the adaptive manager for eligible full seasons.",
        "",
        "|Model|Club|Seed|Status|Pts|Rank|Δ pts|Calls|Tokens|USD|Reserved USD|Time (s)|",
        "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for model in models:
        folder = root / ("model-" + sha256(model.encode()).hexdigest()[:12])
        print(model, flush=True)
        report_data = evaluate(
            folder, scenarios, "openrouter", model, resume, budget=budget
        )
        for pair in report_data["pairs"]:
            result = read(folder / pair["candidate"] / "result.json")
            record = result["record"]
            status = (
                "incomplete"
                if not result["complete"]
                else ("ineligible" if pair["exclusion"] else "complete")
            )
            delta = pair["delta"]
            link = f"{folder.name}/report.md"
            rows.append(
                dict(
                    model=model,
                    report=link,
                    status=status,
                    **pair,
                    record=record,
                    usage=budget.usage(pair["candidate"]),
                )
            )
            lines.append(
                f"|[{model}]({link})|{pair['club']}|{pair['seed']}|{status}|{record['pts']}|{record['rank']}|"
                f"{delta if delta is not None else '—'}|{result['calls']}|{result['tokens']}|"
                f"{result['cost']:.9f}|{result['reserved']:.9f}|{result['latency_ms'] / 1000:.2f}|"
            )
        save(root / "comparison.json", rows)
        (root / "comparison.md").write_text("\n".join(lines) + "\n")
        if report_data["completion"] < 1:
            return False
    return True
