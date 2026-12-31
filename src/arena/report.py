"""The numbers the site shows, derived from the result files."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from statistics import median

from .outcome import GROUP_OF, GROUPS, OUTCOMES, VIOLATION_DISPUTES, classify, tally


def load(results: Path) -> dict:
    """Every result file, keyed by track and checker."""
    tracks = {
        track: {p.stem: json.loads(p.read_text()) for p in sorted((results / track).glob("*.json"))}
        for track in ("conformance", "gbt", "mt", "coverage", "examples", "multiworker", "scaling", "timing")
    }
    tracks["timing_own"] = {
        p.name: {r.stem: json.loads(r.read_text()) for r in sorted(p.glob("*.json"))}
        for p in sorted((results / "timing-own").glob("*"))
        if p.is_dir()
    }
    tracks["repeatability"] = {p.name: shards(p) for p in sorted((results / "repeatability").glob("*")) if p.is_dir()}
    tracks["corpus"] = {
        p.name: {r.stem: json.loads(r.read_text()) for r in sorted(p.glob("*.json"))}
        for p in sorted((results / "corpus").glob("*"))
        if p.is_dir()
    }
    tracks["corpus_timing"] = {
        p.name: {r.stem: json.loads(r.read_text()) for r in sorted(p.glob("*.json"))}
        for p in sorted((results / "corpus-timing").glob("*"))
        if p.is_dir()
    }
    tracks["timing"] = timings(tracks["examples"], tracks["timing"])
    findings = results / "findings.json"
    tracks["findings"] = json.loads(findings.read_text()) if findings.exists() else {"fuzztla": "", "findings": []}
    return tracks


def shards(directory: Path) -> dict:
    """A checker's repeatability shards as one result."""
    files = [json.loads(p.read_text()) for p in sorted(directory.glob("*.json"))]
    return {**files[0], "models": sorted((m for f in files for m in f["models"]), key=lambda m: m["model"])}


def timings(ex: dict[str, dict], timed_runs: dict[str, dict]) -> dict[str, dict]:
    """The real-specs results with the timing track's numbers in place of their single runs.

    A run of the timing track is the median of its rounds, and keeps them. Its
    outcome is "agree" only when every round agrees. Without a timing track, as
    in older results, these are the real-specs results.
    """
    out = dict(ex)
    for id, d in timed_runs.items():
        if id not in ex:  # without its real-specs results there is nothing to judge the runs by
            continue
        by_model: dict[str, list[dict]] = {}
        for r in d["runs"]:
            by_model.setdefault(r["model"], []).append(r)
        runs = [
            {
                **rounds[0],
                **{k: median(r[k] for r in rounds) for k in ("seconds", "cpu_seconds", "rss_mb")},
                "outcome": next((r["outcome"] for r in rounds if r["outcome"] != "agree"), "agree"),
                "rounds": rounds,
            }
            for rounds in by_model.values()
        ]
        out[id] = {**ex.get(id, {}), **d, "version": d.get("version", ""), "runs": runs}
    return out


def normalize_outcome(outcome: str, expected: str = "") -> str:
    """Map legacy `violation disputed` in older result files to missed or false violation when direction is known."""
    if outcome == "violation disputed":
        return "missed violation" if expected == "violation" else "false violation" if expected == "pass" else outcome
    return outcome


def groups(counts: dict[str, int]) -> dict[str, int]:
    out = dict.fromkeys(GROUPS, 0)
    for outcome, n in counts.items():
        group = GROUP_OF.get(outcome, "disputed" if outcome == "violation disputed" else None)
        if group:
            out[group] += n
    return out


def conformance(data: dict) -> dict:
    """Shares of each outcome group, and the disputes per 1,000 compared modules by how they were settled."""
    counts = {**dict.fromkeys(OUTCOMES, 0), **data["counts"]}  # results older than an outcome lack it
    judgments = data["judgments"]
    excluded = sum(data.get("excluded", {}).values())
    compared = sum(counts.values())
    total = compared + excluded
    g = groups(counts)
    return {
        "total": total,
        "compared": compared,
        "excluded": excluded,
        "counts": counts,
        "groups": g,
        "judgments": judgments,
        "share": {k: v / compared if compared else 0 for k, v in g.items()},
        "per_1k": {k: 1000 * v / compared if compared else 0 for k, v in judgments.items()},
    }


# The tracks a checker is ranked on. MT compares a checker with itself.
RANKED = ("conformance", "gbt")


def ranking(data: dict) -> dict[str, dict]:
    """Each checker's place, on four keys in order.

    Fewer missed and false violations, then a smaller share of unsupported and
    failed modules, both pooled over the ranked tracks. Then more PBT agreement,
    then fewer PBT disputes. A violation dispute that a judgment settled for the
    checker is left out of the first key. `place` is None for a checker without a
    result on every ranked track for the same corpus as most: its numbers cover
    other modules. TLC, the reference, is not ranked. Equal numbers share a
    place, shown as "2=".
    """
    tracks = [{id: c for id, c in data.get(track, {}).items() if id != "tlc"} for track in RANKED]
    tracks = [(t, Counter(c.get("corpus_id") for c in t.values()).most_common(1)[0][0]) for t in tracks if t]
    out = {}
    for id in {id for t, _ in tracks for id in t}:
        mine = [(t[id], corpus) for t, corpus in tracks if id in t]
        counts = [c["counts"] for c, _ in mine]
        compared = sum(sum(c.values()) for c in counts)
        failed = sum(g["unsupported"] + g["failed"] for g in map(groups, counts))
        out[id] = {
            "violations": sum(c.get(o, 0) for c in counts for o in VIOLATION_DISPUTES)
            - sum(c.get("cleared", 0) for c, _ in mine),
            "failed": failed,
            "failed_share": failed / compared if compared else 0,
            "complete": len(mine) == len(tracks) and all(c.get("corpus_id") == corpus for c, corpus in mine),
        }
    # PBT's counts alone: each checker's share that agrees, and its disputes.
    pbt = {}
    for id, c in data.get("conformance", {}).items():
        g = groups(c["counts"])
        pbt[id] = (g["agree"] / (sum(g.values()) or 1), g["disputed"])
    # Each share to the precision the site shows (0.01% and 0.1%), so that equal figures tie.
    keys = {
        id: (r["violations"], round(r["failed_share"], 4), -round(pbt.get(id, (0, 0))[0], 3), pbt.get(id, (0, 0))[1])
        for id, r in out.items()
        if r["complete"]
    }
    for id, r in out.items():
        r["place"] = None
        if id in keys:
            n = 1 + sum(key < keys[id] for key in keys.values())
            r["place"] = f"{n}{'=' if list(keys.values()).count(keys[id]) > 1 else ''}"
    return out


def tlc_conformance(campaigns: dict[str, dict]) -> dict | None:
    """TLC's side of every campaign: the disputes settled against TLC per 1,000 compared modules."""
    total = sum(sum(c["counts"].values()) for c in campaigns.values())
    if not total:
        return None
    defects = sum(c["judgments"]["TLC defect"] for c in campaigns.values())
    return {"total": total, "defects": defects, "per_1k": 1000 * defects / total}


def coverage(data: dict) -> dict:
    """Outcomes of the targeted feature coverage suite."""
    runs = data["runs"]
    counts = tally([r["outcome"] for r in runs])
    return {"total": len(runs), "counts": counts, "groups": groups(counts), "supported": counts["agree"]}


def spread(values: list[float]) -> tuple[float, float, float]:
    """The median, least, and most of the rounds' values."""
    return median(values), min(values), max(values)


def scaling(data: dict) -> dict:
    """Wall-clock time per worker count, over the models that reach the recorded result in every run."""
    by_model: dict[str, list[dict]] = {}
    for r in data["runs"]:
        by_model.setdefault(r["model"], []).append(r)
    kept = [runs for runs in by_model.values() if all(r["outcome"] == "agree" for r in runs)]
    totals: dict[int, dict[int, float]] = {}
    for runs in kept:
        for r in runs:
            rounds = totals.setdefault(r["workers"], {})
            rounds[r.get("round", 0)] = rounds.get(r.get("round", 0), 0) + r["seconds"]
    total = data.get("fixed_models", len(by_model))  # a model the checker does not solve has no run
    return {"models": len(kept), "total": total, "seconds": {n: spread(list(v.values())) for n, v in totals.items()}}


def multiworker_parity(single: dict | None, multi: dict, one_worker: dict[str, str] | None = None) -> dict:
    """Compare multi-worker runs with single-worker runs on the same models, leaving out those of `one_worker`."""
    left = set(one_worker or ())
    multi = {
        **multi,
        "runs": [r for r in multi["runs"] if r["model"] not in left],
        "unrun": [m for m in multi.get("unrun", []) if m not in left],
    }
    s_multi = examples(multi)
    if not single:
        return {
            "workers": multi.get("workers", 1),
            "total": s_multi["total"],
            "solved": s_multi["solved"],
            "compared": 0,
            "matched": 0,
            "outcome_diff": 0,
            "state_diff": 0,
        }
    exp = multi["expected"]
    by_single = {r["model"]: r for r in single["runs"]}
    compared = matched = outcome_diff = state_diff = 0
    for r in multi["runs"]:
        base = by_single.get(r["model"])
        if not base:
            continue
        compared += 1
        want = exp.get(r["model"], [""])[0]
        o1 = normalize_outcome(base["outcome"], want)
        o2 = normalize_outcome(r["outcome"], want)
        if o1 != o2:
            outcome_diff += 1
        elif want == "pass" and None not in (base.get("states"), r.get("states")) and base["states"] != r["states"]:
            state_diff += 1
        else:
            matched += 1
    return {
        "workers": multi.get("workers", 1),
        "total": s_multi["total"],
        "solved": s_multi["solved"],
        "compared": compared,
        "matched": matched,
        "outcome_diff": outcome_diff,
        "state_diff": state_diff,
    }


def repeatability(data: dict, *, nonzero: bool = False, one_worker: dict[str, str] | None = None) -> dict:
    """The share of runs, per worker count, that agree with a model's usual 1-worker result.

    Two results agree as outcome.classify says they do. A model the checker could not finish with one worker, or that no run reached, is
    listed apart. `differed` holds every model where any run gave another result, and `single` the models
    of `one_worker` (examples.one_worker), of which only the 1-worker runs count.
    """
    shares = {n: [0, 0] for n in data["workers"]}
    differed, skipped, single = [], [], []
    for m in data["models"]:
        if m["skipped"]:
            skipped.append((m["model"], m["skipped"]))
            continue
        verdict, status, states = max(m["runs"]["1"], key=lambda r: r[-1])[:-1]
        differs = False
        runs = m["runs"]
        if one_worker and m["model"] in one_worker:
            single.append((m["model"], one_worker[m["model"]]))
            runs = {"1": runs["1"]}
        for n, results in runs.items():
            for got, got_status, got_states, count in results:
                outcome = classify(verdict, got, states, got_states, nonzero=nonzero, other_status=status, got_status=got_status)
                shares[int(n)][0] += count if outcome == "agree" else 0
                shares[int(n)][1] += count
                differs = differs or outcome != "agree"
        if differs:
            differed.append(m)
    return {"shares": shares, "differed": differed, "skipped": skipped, "single": single}


def examples(data: dict) -> dict:
    """Outcomes, and the checker's own time and memory."""
    runs = data["runs"]
    expected = data["expected"]
    counts = tally([normalize_outcome(r["outcome"], expected.get(r["model"], [""])[0]) for r in runs])
    return {
        "total": len(runs),
        "counts": counts,
        "groups": groups(counts),
        "solved": counts["agree"],
        "unrun": len(data.get("unrun", [])),
    }


# A checker that solves fewer of the models is not timed, so that it does not
# narrow the models every other checker is timed on.
TIMED_SHARE = 0.9


def timed(data: dict) -> bool:
    s = examples(data)
    return not s["unrun"] and s["solved"] >= TIMED_SHARE * s["total"]


def rate_per_min(count: int | None, seconds: float) -> float | None:
    """States per minute from a count and wall-clock seconds, or None when unmeasured."""
    return None if count is None or seconds <= 0 else 60 * count / seconds


def run_rates(r: dict) -> tuple[float | None, float | None]:
    """(generated/min, distinct/min) for one run, using its wall-clock seconds."""
    return rate_per_min(r.get("generated"), r["seconds"]), rate_per_min(r.get("states"), r["seconds"])


def exposes_metrics(data: dict) -> bool | None:
    """Whether the checker exposes depth, states generated, and distinct states on complete-search runs.

    Returns False when agreed passing runs omit a recorded metric, None for older results
    that predate generated/depth recording (when distinct states are present), and True when all three are present.
    """
    expected = data["expected"]
    runs = [r for r in data["runs"] if r["outcome"] == "agree" and expected.get(r["model"], [""])[0] == "pass"]
    if not runs:
        return None
    if any(r.get("states") is None for r in runs):
        return False
    if not any("generated" in r or "depth" in r for r in runs):
        return None
    return all(r.get("generated") is not None and r.get("depth") is not None for r in runs)


PERF_FIELDS = (
    "cpu_range",
    "seconds_range",
    "rss_range",
    "cpu_seconds",
    "seconds",
    "rss_mb",
    "depth",
    "generated",
    "states",
    "generated_per_min",
    "distinct_per_min",
)


def _present(runs: list[dict], key: str) -> list | None:
    vals = [v for r in runs if (v := r.get(key)) is not None]
    return vals if runs and len(vals) == len(runs) else None


def _over_rounds(runs: list[dict], key: str, total) -> tuple[float | None, tuple[float, float] | None]:
    """`total` of the runs' `key`: the median over rounds, and the least and most of them.

    Results with one run per model have no spread.
    """
    if not runs or _present(runs, key) is None:
        return None, None
    if not all("rounds" in r for r in runs):
        return total(r[key] for r in runs), None
    mid, low, high = spread([total(r[key] for r in one) for one in zip(*(r["rounds"] for r in runs), strict=True)])
    return mid, (low, high)


def _summarize_runs(runs: list[dict], metric_runs: list[dict]) -> dict:
    gens = _present(metric_runs, "generated")
    dists = _present(metric_runs, "states")
    depths = _present(metric_runs, "depth")
    metric_seconds = sum(r["seconds"] for r in metric_runs)
    generated = None if gens is None else sum(gens)
    states = None if dists is None else sum(dists)
    depth = None if depths is None else max(depths)
    cpu, cpu_range = _over_rounds(runs, "cpu_seconds", sum)
    seconds, seconds_range = _over_rounds(runs, "seconds", sum)
    rss, rss_range = _over_rounds(runs, "rss_mb", median)
    return {
        "cpu_seconds": cpu,
        "cpu_range": cpu_range,
        "seconds": seconds,
        "seconds_range": seconds_range,
        "rss_mb": rss,
        "rss_range": rss_range,
        "depth": depth,
        "generated": generated,
        "states": states,
        "generated_per_min": rate_per_min(generated, metric_seconds),
        "distinct_per_min": rate_per_min(states, metric_seconds),
    }


def shared(ex: dict[str, dict], *, kind: str = "") -> tuple[dict[str, dict], list[str]]:
    """Each timed checker's solved runs by model, and the models all of them solve.

    Where some results were timed in rounds, only those count: a single run from
    another machine does not compare with them.
    """
    rounded = {id for id, d in ex.items() if any("rounds" in r for r in d["runs"])}
    solved = {
        id: {r["model"]: r for r in d["runs"] if r["outcome"] == "agree"}
        for id, d in ex.items()
        if timed(d) and (not rounded or id in rounded)
    }
    models = sorted(set.intersection(*map(set, solved.values()))) if solved else []
    if kind and solved:
        expected = ex[next(iter(solved))]["expected"]
        models = [m for m in models if expected.get(m, [""])[0] == kind]
    return solved, models


def performance(ex: dict[str, dict], *, kind: str = "") -> tuple[int, dict[str, dict]]:
    """The number of models every timed checker solves, and each timed checker's time, memory, and exploration metrics.

    Each checker is measured on the same models: a model one timed checker fails is left out for all.
    When `kind` is "pass" or "violation", restricts to shared models with that recorded verdict so
    exhaustive verification and counterexample discovery can be compared separately. Otherwise,
    depth, state counts, and states/min come from the complete-search ("pass") models among them.
    """
    solved, models = shared(ex, kind=kind)
    out = {id: {**dict.fromkeys(PERF_FIELDS), "exposes_metrics": exposes_metrics(d)} for id, d in ex.items()}
    for id, by_model in solved.items():
        runs = [by_model[m] for m in models]
        metric_runs = [by_model[m] for m in models if ex[id]["expected"].get(m, [""])[0] == "pass"]
        out[id] = {**_summarize_runs(runs, metric_runs), "exposes_metrics": exposes_metrics(ex[id])}
    return len(models), out


def temporal(runs: list[dict], key: str, chosen: set[str]) -> dict[str, int] | None:
    """How a checker does on the `chosen` runs, those with a temporal property: the count of each
    outcome group and of `bad trace`, and their total; None where it ran none of them."""
    outcomes = [r["outcome"] for r in runs if r[key] in chosen]
    if not outcomes:
        return None
    counts = {group: sum(GROUP_OF[o] == group for o in outcomes) for group in GROUPS}
    return {**counts, "bad trace": outcomes.count("bad trace"), "total": len(outcomes)}


def ranks(perf: dict[str, dict], range_key: str) -> dict[str, str]:
    """Each timed checker's place, best first, with overlapping spreads tied.

    A new place starts only where a spread lies wholly above every one before it,
    so two checkers whose spreads overlap never get different places. A shared
    place is shown as "2=".
    """
    ranges = sorted((p[range_key], id) for id, p in perf.items() if p.get(range_key))
    places, place, top = {}, 0, float("-inf")
    for i, ((low, high), id) in enumerate(ranges, 1):
        if low > top:
            place = i
        places[id], top = place, max(top, high)
    return {id: f"{n}{'=' if list(places.values()).count(n) > 1 else ''}" for id, n in places.items()}


def findings(data: dict, labels: tuple[str, ...]) -> dict:
    mine = [f for f in data["findings"] if set(f["labels"]) & set(labels)]
    return {"open": sum(f["state"] == "open" for f in mine), "closed": sum(f["state"] == "closed" for f in mine), "list": mine}
