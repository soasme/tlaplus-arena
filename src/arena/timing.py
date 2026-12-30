"""The timed runs: the checkers on one machine, taking turns, several rounds.

`timing` times the tlaplus/Examples models every timed checker solves, for the
performance page, and `corpus-timing` those of a corpus tier. `scaling` times
fixed models at several worker counts. `timing` and `scaling` are split over jobs
by model, so the checkers of one model always share a machine.
"""

from __future__ import annotations

import json
import os
import platform
import time
from dataclasses import asdict, replace
from pathlib import Path

from . import examples, report
from .corpus import Model
from .registry import RESULTS, Checker, ci_run, tlc_revision

ROUNDS = 3
BUDGET = 5 * 3600  # seconds after which no further round starts: a hosted job ends at six hours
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
    chosen: list[tuple[Model, Path, str]],
    workers: tuple[int, ...],
    libraries: list[Path],
    tools: dict[str, str],
    *,
    about: dict,
    timeout: float,
    memory_mb: float,
    rounds: int = ROUNDS,
    budget: float = BUDGET,
    out: Path = RESULTS,
    solves: dict[str, set[str]] | None = None,
) -> Path:
    """Check each model, given as examples.run_models takes it, with each checker, `rounds` times,
    or fewer when another round as long as the ones before would end past `budget` seconds.

    One result file per checker, holding `about` what was timed. The checkers take
    turns on each model, so that a slow spell of the machine falls on all of them,
    and each round starts with the next checker, so that none always runs first.
    """
    runs: dict[str, list[dict]] = {c.id: [] for c in checkers}
    start, done = time.monotonic(), 0
    for round in range(rounds):
        if round and (time.monotonic() - start) * (round + 1) / round > budget:
            break
        done += 1
        for i, (model, root, name) in enumerate(chosen):
            first = (round + i) % len(checkers)
            for n in workers:
                for c in checkers[first:] + checkers[:first]:
                    if solves and c.id in solves and name not in solves[c.id]:
                        continue  # it does not solve this model: there is no time to take
                    result = examples.check(c, model, root, libraries, tools, n, model.timeout or timeout, memory_mb)
                    result = replace(result, model=name)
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
                    "version": c.version(),
                    "tlc": tlc_revision(),
                    **about,
                    "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
                    "date": time.strftime("%Y-%m-%d"),
                    "run": ci_run(),
                    "timeout": timeout,
                    "rounds": done,
                    "runs": runs[c.id],
                },
                indent=1,
            )
            + "\n"
        )
    return directory


def examples_models(examples_dir: Path, names: set[str]) -> list[tuple[Model, Path, str]]:
    """The named real-specs models, whatever their runtime."""
    return [m for m in examples.named(examples.models("99:99:99"), examples_dir) if m[2] in names]


def tier(
    name: str,
    checkers: dict[str, Checker],
    sources: Path,
    libraries: list[Path],
    tools: dict[str, str],
    *,
    timeout: float,
    memory_mb: float,
    rounds: int = ROUNDS,
    results: Path = RESULTS,
) -> Path | None:
    """Time the models of a corpus tier that its results let us time, or nothing when they let none."""
    solved, names = report.shared(report.load(results)["corpus"].get(name, {}))
    if not names:
        return None
    pinned, chosen = examples.tier_models(name, sources)
    return run(
        f"corpus-timing/{name}",
        [checkers[id] for id in solved],
        [m for m in chosen if m[2] in names],
        (1,),
        libraries,
        tools,
        about={"tier": name, "sources": pinned},
        timeout=timeout,
        memory_mb=memory_mb,
        rounds=rounds,
        out=results,
    )


def solves(results: Path) -> dict[str, set[str]]:
    """The models each checker's real-specs run reaches the recorded result on."""
    ex = report.load(results)["examples"]
    return {id: {r["model"] for r in d["runs"] if r["outcome"] == "agree"} for id, d in ex.items()}


def untimed(results: Path, checkers: dict[str, Checker]) -> list[str]:
    """The checkers that solve some real specs but too few to be timed with the others, so are timed beside TLC."""
    ex = report.load(results)["examples"]
    return [id for id, d in ex.items() if id in checkers and not report.timed(d) and report.examples(d)["solved"]]


def shard(names: set[str], index: int, count: int) -> set[str]:
    """The models job `index` of `count` times."""
    return set(sorted(names)[index::count])


def merge_shards(shards: Path, out: Path) -> None:
    """One result file per checker from those of the jobs of a track, which each time some of the models."""
    parts: dict[str, list[dict]] = {}
    for path in sorted(shards.rglob("*.json")):
        parts.setdefault(path.name, []).append(json.loads(path.read_text()))
    out.mkdir(parents=True, exist_ok=True)
    for name, files in parts.items():
        rounds = min(f["rounds"] for f in files)
        # A round only some jobs finished would sum to less than the others.
        runs = [r for f in files for r in f["runs"] if r["round"] < rounds]
        merged = {**files[0], "rounds": rounds, "runs": runs}
        (out / name).write_text(json.dumps(merged, indent=1) + "\n")


def timed_models(results: Path) -> tuple[list[str], set[str]]:
    """The checkers the real-specs results let us time, and the models all of them solve."""
    solved, models = report.shared(report.load(results)["examples"])
    return list(solved), set(models)
