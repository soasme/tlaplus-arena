"""A build of Manyan from a commit, timed with and without -comp beside ttla.

With a base commit, both builds also run with -jit, and each model's two -jit runs are set side by side.

A check's CPU time is its cgroup's (examples.check_cgroup), so that a compiler Manyan stops
and does not wait for still counts. For work on Manyan, not for the site: it writes to its own directory, which the
compare workflow keeps as a run artifact, and publishes nothing.
"""

from __future__ import annotations

import csv
import json
import shutil
from dataclasses import replace
from pathlib import Path
from statistics import median

from . import registry, report, timing
from .registry import RESULTS, Checker


def contenders(checkers: dict[str, Checker], binary: Path, commit: str, base: tuple[Path, str] | None = None) -> list[Checker]:
    """The build with -comp, the same build without it, and ttla; with a `base` binary and commit,
    also the build and the base with -jit."""
    manyan = checkers["manyan"]

    def built(id: str, name: str, flags: tuple[str, ...], binary: Path, commit: str) -> Checker:
        (registry.RELEASES / id).mkdir(parents=True, exist_ok=True)
        shutil.copy(binary, registry.RELEASES / id / "manyan")
        run = (manyan.run[0], *flags, *manyan.run[1:])
        return replace(manyan, id=id, name=name, preset="", url="built here", exe="manyan", commit=commit, run=run)

    comp = built("manyan-comp", "Manyan build -comp", ("-comp",), binary, commit)
    plain = built("manyan-build", "Manyan build", (), binary, commit)
    if base is None:
        return [comp, plain, checkers["ttla"]]
    jit = built("manyan-jit", "Manyan build -jit", ("-jit",), binary, commit)
    return [comp, jit, plain, checkers["ttla"], built("manyan-base", "Manyan base -jit", ("-jit",), *base)]


def mark(base: list[float], head: list[float]) -> str:
    """The head beside the base, tied where their rounds' spreads overlap, as on the site."""
    if max(head) < min(base):
        return "faster"
    return "slower" if min(head) > max(base) else "="


def versus(runs: dict[str, list[dict]]) -> list[str]:
    """Each model's base and head -jit runs side by side: median wall and CPU seconds, distinct states."""
    by_model: dict[str, dict[str, list[dict]]] = {}
    for id in ("manyan-base", "manyan-jit"):
        for r in runs[id]:
            by_model.setdefault(r["model"], {}).setdefault(id, []).append(r)
    lines = ["", "Base and head, both with -jit, per model. `=`: the rounds' spreads overlap.", ""]
    lines += ["| model | wall s base | head | | CPU s base | head | | distinct base | head |", "|---" * 9 + "|"]
    for model, sides in sorted(by_model.items()):
        base, head = sides["manyan-base"], sides["manyan-jit"]
        cells = [model]
        for key in ("seconds", "cpu_seconds"):
            old, new = [r[key] for r in base], [r[key] for r in head]
            agreed = all(r["outcome"] == "agree" for r in base + head)
            cells += [f"{median(old):.3f}", f"{median(new):.3f}", mark(old, new) if agreed else "not agreed"]
        cells += ["/".join(sorted({str(r.get("states")) for r in side})) for side in (base, head)]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def summarize(directory: Path, ids: list[str]) -> None:
    """Write cpu.csv, each model's median CPU seconds, and summary.md, each checker's total.

    Only the models every checker solves in every round are summed; a total is the
    median over the rounds of each round's sum, as on the site.
    """
    runs = {id: json.loads((directory / "timing" / f"{id}.json").read_text())["runs"] for id in ids}
    failed = {(r["model"], id): r["outcome"] for id in ids for r in runs[id] if r["outcome"] != "agree"}
    models = sorted({r["model"] for r in runs[ids[0]]} - {model for model, _ in failed})
    seconds: dict[str, dict[str, list[float]]] = {id: {m: [] for m in models} for id in ids}
    for id in ids:
        for r in runs[id]:
            if r["model"] in seconds[id]:
                seconds[id][r["model"]].append(r["cpu_seconds"])
    with (directory / "cpu.csv").open("w", newline="") as file:
        rows = csv.writer(file)
        rows.writerow(["model", *(f"{id}_cpu_s" for id in ids)])
        rows.writerows([m, *(median(seconds[id][m]) for id in ids)] for m in models)
    totals = {id: median(sum(one) for one in zip(*seconds[id].values(), strict=True)) for id in ids} if models else {}
    lines = [f"CPU seconds over the {len(models)} models all of {', '.join(ids)} solve. Not published numbers.", ""]
    lines += ["| checker | CPU s | / ttla |", "|---|---|---|"]
    lines += [f"| {id} | {total:.2f} | {total / totals['ttla']:.2f} |" for id, total in totals.items()]
    lines += ["", "Runs that did not agree:" if failed else "Every run agreed."]
    lines += [f"- {id}: {model}: {outcome}" for (model, id), outcome in sorted(failed.items())]
    if "manyan-base" in runs:
        lines += versus(runs)
    (directory / "summary.md").write_text("\n".join(lines) + "\n")


def run(
    checkers: dict[str, Checker],
    binary: Path,
    commit: str,
    examples_dir: Path,
    libraries: list[Path],
    tools: dict[str, str],
    out: Path,
    *,
    timeout: float,
    memory_mb: float,
    rounds: int,
    results: Path = RESULTS,
    base: tuple[Path, str] | None = None,
) -> Path:
    """Time the contenders in turns over the models of the site's performance table."""
    _, names = report.shared(report.load(results)["timing"])
    if not names:
        raise ValueError(f"{results} has no published timing results to take the models from")
    chosen = timing.examples_models(examples_dir, set(names))
    found = contenders(checkers, binary, commit, base)
    about = {"examples": examples_dir.name.rsplit("-", 1)[-1][:12]}
    timing.run(
        "timing",
        found,
        chosen,
        (1,),
        libraries,
        tools,
        about=about,
        timeout=timeout,
        memory_mb=memory_mb,
        rounds=rounds,
        out=out,
    )
    summarize(out, [c.id for c in found])
    return out / "summary.md"
