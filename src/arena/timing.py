"""The timed runs: every checker on one machine, taking turns, several rounds.

`timing` times the tlaplus/Examples models every timed checker solves, for the
performance page. `scaling` times fixed models at several worker counts.
"""

from __future__ import annotations

import json
import os
import platform
import time
from dataclasses import asdict
from pathlib import Path

from . import examples, report
from .registry import RESULTS, Checker, ci_run, tlc_revision

ROUNDS = 3
WORKERS = (1, 2, 4)  # a hosted runner has four CPUs
# Models of tlaplus/Examples with state spaces large enough to keep several workers busy.
SCALING_MODELS = (
    "CoffeeCan/CoffeeCan1000Beans",
    "NanoBlockchain/MCNanoMedium",
    "SlushProtocol/SlushSmall",
    "btree/MCbtree",
    "ewd998/EWD998PCal",
    "transaction_commit/PaxosCommit",
)


def run(
    track: str,
    checkers: list[Checker],
    names: set[str],
    workers: tuple[int, ...],
    examples_dir: Path,
    libraries: list[Path],
    tools: dict[str, str],
    *,
    timeout: float,
    memory_mb: float,
    rounds: int = ROUNDS,
    out: Path = RESULTS,
) -> Path:
    """Check the named models with each checker, `rounds` times; one result file per checker.

    The checkers take turns on each model, so that a slow spell of the machine
    falls on all of them, and each round starts with the next checker, so that
    none always runs first.
    """
    chosen = [m for m in examples.models("99:99:99") if m.path.removeprefix("specifications/").removesuffix(".cfg") in names]
    runs: dict[str, list[dict]] = {c.id: [] for c in checkers}
    for round in range(rounds):
        for i, model in enumerate(chosen):
            first = (round + i) % len(checkers)
            for n in workers:
                for c in checkers[first:] + checkers[:first]:
                    result = examples.check(c, model, examples_dir, libraries, tools, n, timeout, memory_mb)
                    runs[c.id].append({**asdict(result), "workers": n, "round": round})
                    print(f"[{track} {round + 1}/{rounds}] {result.model} {c.id} x{n}: {result.seconds:.2f} s", flush=True)
    directory = out / track
    directory.mkdir(parents=True, exist_ok=True)
    for c in checkers:
        (directory / f"{c.id}.json").write_text(
            json.dumps(
                {
                    "checker": c.id,
                    "revision": c.revision(),
                    "tlc": tlc_revision(),
                    "examples": examples_dir.name.rsplit("-", 1)[-1][:12],
                    "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
                    "date": time.strftime("%Y-%m-%d"),
                    "run": ci_run(),
                    "timeout": timeout,
                    "rounds": rounds,
                    "runs": runs[c.id],
                },
                indent=1,
            )
            + "\n"
        )
    return directory


def timed_models(results: Path) -> tuple[list[str], set[str]]:
    """The checkers the real-specs results let us time, and the models all of them solve."""
    solved, models = report.shared(report.load(results)["examples"])
    return list(solved), set(models)
