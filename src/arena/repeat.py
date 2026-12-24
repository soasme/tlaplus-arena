"""The repeatability track: every model many times at 1, 4 and 8 workers.

A search with several workers can lose states in one run and not in the next,
so one run can hide the bug. This track repeats the real-specs models, and the
specs of tlaplus/tlaplus#1569, and keeps how often each result came up.
"""

from __future__ import annotations

import json
import os
import platform
import time
from collections import Counter
from pathlib import Path

from . import coverage, examples
from .outcome import EVALUATION_STATUSES
from .registry import RESULTS, Checker, ci_run

WORKERS = (1, 4, 8)
RUNS = 20
# The features this track repeats too: they lose states or a violation with several workers in TLC.
FEATURES = ("depth", "environment_controller")
# A model the checker cannot finish with one worker has no result to repeat.
UNFINISHED = ("timeout", "out of memory")


def models(examples_dir: Path, max_runtime: str) -> list[tuple[examples.Model, Path]]:
    """The real-specs models and the specs of FEATURES, each with the directory its paths start at."""
    features = {f.id: f for f in coverage.load_features()}
    extra = [
        examples.Model(f.config, f.module, "00:00:01", f.expected, f.states, f.status) for f in (features[i] for i in FEATURES)
    ]
    return [(m, examples_dir) for m in examples.models(examples_dir, max_runtime)] + [(m, coverage.FEATURES_DIR) for m in extra]


def result(run: examples.Run) -> tuple[str, int | None, int | None]:
    """What two runs of one model should share: the verdict, its exit status, and for a pass the distinct states.

    A search that stops at a violation or an error has seen as many states as its
    schedule let it, so their number is not compared.
    """
    status = EVALUATION_STATUSES[0] if run.status in EVALUATION_STATUSES else run.status
    return run.got, status, run.states if run.got == "pass" else None


def run(
    checker: Checker,
    examples_dir: Path,
    libraries: list[Path],
    tools: dict[str, str],
    *,
    runs: int,
    shard: int,
    shards: int,
    budget: float,
    timeout: float,
    memory_mb: float,
    max_runtime: str,
    out: Path = RESULTS,
) -> Path:
    """Repeat one shard of the models, starting no run once `budget` seconds have passed.

    The worker counts take turns, so that a model cut off has about as many runs of each.
    """
    chosen = models(examples_dir, max_runtime)
    deadline = time.monotonic() + budget
    repeated = []
    for model, root in chosen[shard::shards]:
        name = model.path.removeprefix("specifications/").removesuffix(".cfg")
        seen: dict[int, Counter] = {n: Counter() for n in WORKERS}
        skipped = ""
        for n in (n for _ in range(runs) for n in WORKERS):
            if time.monotonic() >= deadline:
                skipped = "" if seen[WORKERS[-1]] else "the job ran out of time"
                break
            got = examples.check(checker, model, root, libraries, tools, n, timeout, memory_mb)
            first = not any(seen.values())
            seen[n][result(got)] += 1
            print(f"[repeatability] {name} x{n}: {' '.join(map(str, result(got)))} in {got.seconds:.2f} s", flush=True)
            if first and got.got in UNFINISHED:
                skipped = f"{got.got} with 1 worker"
                break
        counts = {str(n): [[*r, k] for r, k in c.most_common()] for n, c in seen.items() if c}
        repeated.append({"model": name, "runs": counts, "skipped": skipped})
    path = out / "repeatability" / checker.id / f"{shard}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "checker": checker.id,
                "revision": checker.revision(),
                "examples": examples_dir.name.rsplit("-", 1)[-1][:12],
                "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
                "date": time.strftime("%Y-%m-%d"),
                "run": ci_run(),
                "workers": WORKERS,
                "repeats": runs,
                "timeout": timeout,
                "total": len(chosen),
                "models": repeated,
            },
            indent=1,
        )
        + "\n"
    )
    return path
