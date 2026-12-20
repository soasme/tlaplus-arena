"""The CPU scaling track: the same models at 1, 2, 4, and 8 workers, timed."""

from __future__ import annotations

import json
import os
import platform
import time
from dataclasses import asdict
from pathlib import Path

from . import examples
from .registry import RESULTS, Checker, ci_run

WORKERS = (1, 2, 4, 8)
# Models of tlaplus/Examples with state spaces large enough to keep several workers busy.
MODELS = (
    "CoffeeCan/CoffeeCan1000Beans",
    "NanoBlockchain/MCNanoMedium",
    "SlushProtocol/SlushSmall",
    "btree/MCbtree",
    "ewd998/EWD998PCal",
    "transaction_commit/PaxosCommit",
)


def run(
    checker: Checker,
    examples_dir: Path,
    libraries: list[Path],
    tools: dict[str, str],
    *,
    timeout: float,
    memory_mb: float,
) -> Path:
    """Check each model at each worker count; the result file says what the machine was."""
    chosen = [
        m
        for m in examples.models(examples_dir, "99:99:99")
        if m.path.removeprefix("specifications/").removesuffix(".cfg") in MODELS
    ]
    runs = []
    for model in chosen:
        for workers in WORKERS:
            result = examples.check(checker, model, examples_dir, libraries, tools, workers, timeout, memory_mb)
            runs.append({**asdict(result), "workers": workers})
            print(f"[scaling] {result.model} x{workers}: {result.outcome} in {result.seconds:.2f} s", flush=True)
    path = RESULTS / "scaling" / f"{checker.id}.json"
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
                "timeout": timeout,
                "runs": runs,
            },
            indent=1,
        )
        + "\n"
    )
    return path
