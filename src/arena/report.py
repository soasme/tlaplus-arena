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
        for track in ("conformance", "examples")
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
    """Shares of each outcome group, and the disputes per 1,000 modules by how they were settled."""
    counts = {**dict.fromkeys(OUTCOMES, 0), **data["counts"]}  # results older than an outcome lack it
    judgments = data["judgments"]
    total = sum(counts.values())
    g = groups(counts)
    return {
        "total": total,
        "counts": counts,
        "groups": g,
        "judgments": judgments,
        "share": {k: v / total if total else 0 for k, v in g.items()},
        "per_1k": {k: 1000 * v / total if total else 0 for k, v in judgments.items()},
    }


def tlc_conformance(campaigns: dict[str, dict]) -> dict | None:
    """TLC's side of every campaign: the disputes settled against TLC, and those unresolved, per 1,000 modules."""
    total = sum(sum(c["counts"].values()) for c in campaigns.values())
    if not total:
        return None
    defects = sum(c["judgments"]["TLC defect"] for c in campaigns.values())
    unresolved = sum(c["judgments"]["unresolved"] for c in campaigns.values())
    return {"total": total, "defects": defects, "per_1k": 1000 * defects / total, "unresolved_per_1k": 1000 * unresolved / total}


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


def performance(ex: dict[str, dict]) -> tuple[int, dict[str, dict]]:
    """The number of models every timed checker solves, and each timed checker's time, memory, and exploration metrics.

    Each checker is measured on the same models: a model one timed checker fails is left out for all.
    Depth, state counts, and states/min come from the complete-search (passing) models among them.
    A checker that is not timed has None, and so have metrics in results measured before they were recorded.
    """
    solved = {id: {r["model"]: r for r in d["runs"] if r["outcome"] == "agree"} for id, d in ex.items() if timed(d)}
    models = sorted(set.intersection(*map(set, solved.values()))) if solved else []
    fields = (
        "cpu_seconds",
        "seconds",
        "rss_mb",
        "depth",
        "generated",
        "states",
        "generated_per_min",
        "distinct_per_min",
    )
    out = {id: {**dict.fromkeys(fields), "exposes_metrics": exposes_metrics(d)} for id, d in ex.items()}
    for id, by_model in solved.items():
        runs = [by_model[m] for m in models]
        pass_runs = [by_model[m] for m in models if ex[id]["expected"].get(m, [""])[0] == "pass"]
        cpu = [r.get("cpu_seconds") for r in runs]
        gens = [r.get("generated") for r in pass_runs]
        dists = [r.get("states") for r in pass_runs]
        depths = [r.get("depth") for r in pass_runs]
        pass_seconds = sum(r["seconds"] for r in pass_runs)
        generated = None if not pass_runs or None in gens else sum(gens)
        states = None if not pass_runs or None in dists else sum(dists)
        depth = None if not pass_runs or None in depths else max(depths)
        out[id] = {
            "cpu_seconds": None if None in cpu else sum(cpu),
            "seconds": sum(r["seconds"] for r in runs),
            "rss_mb": median(r["rss_mb"] for r in runs) if runs else None,
            "depth": depth,
            "generated": generated,
            "states": states,
            "generated_per_min": rate_per_min(generated, pass_seconds),
            "distinct_per_min": rate_per_min(states, pass_seconds),
            "exposes_metrics": exposes_metrics(ex[id]),
        }
    return len(models), out


def findings(data: dict, labels: tuple[str, ...]) -> dict:
    mine = [f for f in data["findings"] if set(f["labels"]) & set(labels)]
    return {"open": sum(f["state"] == "open" for f in mine), "closed": sum(f["state"] == "closed" for f in mine), "list": mine}
