"""The numbers the site shows, derived from the result files."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import median

from .outcome import GROUP_OF, GROUPS, OUTCOMES, tally


def load(results: Path) -> dict:
    """Every result file, keyed by track and checker."""
    tracks = {
        track: {p.stem: json.loads(p.read_text()) for p in sorted((results / track).glob("*.json"))}
        for track in ("conformance", "gbt", "mt", "coverage", "examples", "multiworker", "scaling")
    }
    findings = results / "findings.json"
    tracks["findings"] = json.loads(findings.read_text()) if findings.exists() else {"fuzztla": "", "findings": []}
    return tracks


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


def scaling(data: dict) -> dict:
    """Speedup per worker count, over the models that reach the recorded result at every worker count."""
    by_model: dict[str, dict[int, dict]] = {}
    for r in data["runs"]:
        by_model.setdefault(r["model"], {})[r["workers"]] = r
    counts = sorted({r["workers"] for r in data["runs"]})
    kept = [runs for runs in by_model.values() if all(runs.get(n, {}).get("outcome") == "agree" for n in counts)]
    seconds = {n: sum(runs[n]["seconds"] for runs in kept) for n in counts}
    speedup = {n: seconds[counts[0]] / seconds[n] if seconds[n] else None for n in counts}
    return {"models": len(kept), "total": len(by_model), "seconds": seconds, "speedup": speedup}


def multiworker_parity(single: dict | None, multi: dict) -> dict:
    """Compare multi-worker runs with single-worker runs on the same models."""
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
    }


# A checker that solves fewer of the models is not timed, so that it does not
# narrow the models every other checker is timed on.
TIMED_SHARE = 0.9


def timed(data: dict) -> bool:
    s = examples(data)
    return s["solved"] >= TIMED_SHARE * s["total"]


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


def _summarize_runs(runs: list[dict], metric_runs: list[dict]) -> dict:
    cpu = _present(runs, "cpu_seconds")
    gens = _present(metric_runs, "generated")
    dists = _present(metric_runs, "states")
    depths = _present(metric_runs, "depth")
    metric_seconds = sum(r["seconds"] for r in metric_runs)
    generated = None if gens is None else sum(gens)
    states = None if dists is None else sum(dists)
    depth = None if depths is None else max(depths)
    return {
        "cpu_seconds": None if cpu is None else sum(cpu),
        "seconds": sum(r["seconds"] for r in runs) if runs else None,
        "rss_mb": median(r["rss_mb"] for r in runs) if runs else None,
        "depth": depth,
        "generated": generated,
        "states": states,
        "generated_per_min": rate_per_min(generated, metric_seconds),
        "distinct_per_min": rate_per_min(states, metric_seconds),
    }


def performance(ex: dict[str, dict], *, kind: str = "") -> tuple[int, dict[str, dict]]:
    """The number of models every timed checker solves, and each timed checker's time, memory, and exploration metrics.

    Each checker is measured on the same models: a model one timed checker fails is left out for all.
    When `kind` is "pass" or "violation", restricts to shared models with that recorded verdict so
    exhaustive verification and counterexample discovery can be compared separately. Otherwise,
    depth, state counts, and states/min come from the complete-search ("pass") models among them.
    """
    solved = {id: {r["model"]: r for r in d["runs"] if r["outcome"] == "agree"} for id, d in ex.items() if timed(d)}
    models = sorted(set.intersection(*map(set, solved.values()))) if solved else []
    if kind and solved:
        expected = ex[next(iter(solved))]["expected"]
        models = [m for m in models if expected.get(m, [""])[0] == kind]
    out = {id: {**dict.fromkeys(PERF_FIELDS), "exposes_metrics": exposes_metrics(d)} for id, d in ex.items()}
    for id, by_model in solved.items():
        runs = [by_model[m] for m in models]
        metric_runs = [by_model[m] for m in models if ex[id]["expected"].get(m, [""])[0] == "pass"]
        out[id] = {**_summarize_runs(runs, metric_runs), "exposes_metrics": exposes_metrics(ex[id])}
    return len(models), out


def findings(data: dict, labels: tuple[str, ...]) -> dict:
    mine = [f for f in data["findings"] if set(f["labels"]) & set(labels)]
    return {"open": sum(f["state"] == "open" for f in mine), "closed": sum(f["state"] == "closed" for f in mine), "list": mine}
