"""The real-specs track: check tlaplus/Examples' models and time them.

Each model of corpora/examples.toml runs once with the checker, TLC being one
checker like the others. Each run is compared with the result Examples records,
and the distinct states when it records them: what the spec's authors and
Examples' CI expect.
"""

from __future__ import annotations

import contextlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import corpus, lasso
from .corpus import Model
from .outcome import classify, verdict_of_status, violated
from .registry import RESULTS, Checker, ci_run, tlc_revision

COUNTS = re.compile(r"([\d,]+) states? generated(?:\s*\([^)]*\))?,\s*([\d,]+) distinct states? found")
DEPTH = re.compile(r"The depth of the complete state graph search is ([\d,]+)\.")
PROGRESS_DEPTH = re.compile(r"Progress\((\d+)\)")
TAIL = 40  # lines of output kept from a run that does not agree
BUDGET = 5.5 * 3600  # seconds within which every run of a job ends, so that it ends in time to write its results
# Modules every checker provides, which a library must not shadow.
# For assumes_workers: comments that do not nest, an assumption with its indented lines, and module references.
BLOCK_COMMENT = re.compile(r"\(\*.*?\*\)", re.DOTALL)
LINE_COMMENT = re.compile(r"\\\*.*")
ASSUME = re.compile(r"^(?:ASSUME|ASSUMPTION|AXIOM)\b.*(?:\n(?:[ \t].*)?)*", re.MULTILINE)
EXTENDS = re.compile(r"\bEXTENDS\s+(\w+(?:\s*,\s*\w+)*)")
INSTANCE = re.compile(r"\bINSTANCE\s+(\w+)")
STANDARD = {
    "Naturals",
    "Integers",
    "Reals",
    "Sequences",
    "FiniteSets",
    "TLC",
    "Bags",
    "Randomization",
    "RealTime",
    "Toolbox",
    "TLCExt",
}


@dataclass(frozen=True)
class Run:
    model: str
    status: int | None
    seconds: float
    cpu_seconds: float
    rss_mb: float
    states: int | None
    outcome: str
    output: str  # the last TAIL lines, kept only when the outcome is not "agree"
    generated: int | None = None
    depth: int | None = None
    got: str = ""  # the verdict
    violates: tuple[str, ...] = ()  # the invariants or properties the output says are broken
    trace: str = ""  # what lasso.check says of the liveness counterexample


def parse_metrics(output: str) -> tuple[int | None, int | None, int | None]:
    """Generated states, distinct states, and depth from TLC-format statistics or progress lines."""
    counts = COUNTS.findall(output)
    generated, states = (int(counts[-1][0].replace(",", "")), int(counts[-1][1].replace(",", ""))) if counts else (None, None)
    depths = DEPTH.findall(output) or PROGRESS_DEPTH.findall(output)
    depth = int(depths[-1].replace(",", "")) if depths else None
    return generated, states, depth


def models(max_runtime: str, only: str = "") -> list[Model]:
    """The models of the examples tier that Examples records as running in `max_runtime` or less."""
    return [m for source in corpus.load(corpus.EXAMPLES) for m in source.models if m.runtime <= max_runtime and only in m.path]


def assumes_workers(module: Path) -> bool:
    """Whether the module, or one beside it that it extends or instantiates, ASSUMEs something of the worker count."""
    seen, todo = set(), [module]
    while todo:
        path = todo.pop()
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        text = BLOCK_COMMENT.sub("", path.read_text(errors="replace"))
        text = LINE_COMMENT.sub("", text)
        if any('TLCGet("config").worker' in assume for assume in ASSUME.findall(text)):
            return True
        names = INSTANCE.findall(text) + [n for found in EXTENDS.findall(text) for n in re.findall(r"\w+", found)]
        todo += [path.with_name(f"{name}.tla") for name in names]
    return False


def has_property(config: Path) -> bool:
    """Whether a model's configuration lists a temporal property."""
    return config.is_file() and bool(lasso.properties(lasso.sections(config.read_text(errors="replace"))))


def temporal(examples: Path) -> set[str]:
    """The models of the examples tier that check a temporal property, by result name."""
    found = [m for source in corpus.load(corpus.EXAMPLES) for m in source.models]
    return {name for m, root, name in named(found, examples) if has_property(root / m.path)}


def one_worker(examples: Path) -> dict[str, str]:
    """The models whose spec ASSUMEs the worker count, by result name, each with why its runs with more do not count."""
    found = [m for source in corpus.load(corpus.EXAMPLES) for m in source.models]
    return {
        name: 'its spec ASSUMEs something of TLCGet("config").worker, so TLC too gives another result with more workers'
        for m, root, name in named(found, examples)
        if assumes_workers(root / m.module)
    }


def group_rss_mb(group: int) -> float:
    """Resident memory of a process group in MB, from /proc; 0 where there is none, as on macOS."""
    pages = 0
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()  # from the third field, past the command name
        except OSError:  # the process is gone
            continue
        if int(fields[2]) == group:
            pages += int(fields[21])
    return pages * os.sysconf("SC_PAGE_SIZE") / 2**20


def check_cgroup() -> Path | None:
    """A new cgroup below this process's own for one check, where $ARENA_CGROUP asks for one.

    A run's resource usage leaves out a descendant that nothing waited for; its cgroup's CPU time does not. It needs
    cgroup v2 and this process's cgroup delegated to its user, as compare.yml sets up.
    """
    if not os.environ.get("ARENA_CGROUP"):
        return None
    own = Path("/proc/self/cgroup").read_text().strip().removeprefix("0::/")
    return Path(tempfile.mkdtemp(prefix="check-", dir=Path("/sys/fs/cgroup") / own))


def cgroup_cpu_seconds(group: Path) -> float:
    """The CPU time of everything that ran in `group`, after killing what still does; the group is then removed."""
    (group / "cgroup.kill").write_text("1")
    while "populated 1" in (group / "cgroup.events").read_text():
        time.sleep(0.001)
    stat = dict(line.split() for line in (group / "cpu.stat").read_text().splitlines())
    group.rmdir()
    return int(stat["usage_usec"]) / 1e6


def measure(command: list[str], cwd: Path, timeout: float, memory_mb: float) -> tuple[int | None, str, float, float, float, str]:
    """Exit status, the limit the run was killed at ("" if none), wall and CPU seconds, peak resident MB, and output.

    A watchdog kills the run's process group when it outlives `timeout` or holds more than `memory_mb`.
    """
    with tempfile.TemporaryFile() as out:
        group = check_cgroup()
        enter = (lambda: (group / "cgroup.procs").write_text("0")) if group else None
        start = time.perf_counter()
        process = subprocess.Popen(
            command, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True, preexec_fn=enter
        )
        killed, done = [], threading.Event()

        def watch() -> None:
            while not done.wait(0.2):
                over = time.perf_counter() - start > timeout
                limit = "timeout" if over else "out of memory" if group_rss_mb(process.pid) > memory_mb else ""
                if limit:
                    killed.append(limit)
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                    return

        watchdog = threading.Thread(target=watch)
        watchdog.start()
        _, wait_status, usage = os.wait4(process.pid, 0)
        seconds = time.perf_counter() - start
        done.set()
        watchdog.join()
        out.seek(0)
        output = out.read().decode(errors="replace")
    # ru_maxrss is in kilobytes on Linux and bytes on macOS.
    rss_mb = usage.ru_maxrss / (2**20 if platform.system() == "Darwin" else 2**10)
    status = None if killed else os.waitstatus_to_exitcode(wait_status)
    cpu_seconds = cgroup_cpu_seconds(group) if group else usage.ru_utime + usage.ru_stime
    return status, "".join(killed), seconds, cpu_seconds, rss_mb, output


def stage(examples: Path, model: Model, libraries: list[Path], directory: Path) -> None:
    shutil.copytree(examples / Path(model.path).parent, directory)
    for library in libraries:
        for module in library.glob("*.tla"):
            if module.stem not in STANDARD and not (directory / module.name).exists():
                shutil.copy(module, directory)


def check(
    checker: Checker,
    model: Model,
    examples: Path,
    libraries: list[Path],
    tools: dict[str, str],
    workers: int,
    timeout: float,
    memory_mb: float,
) -> Run:
    """Check one model; `tools` fills the command's other placeholders, such as {tla2tools}."""
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp).resolve() / "spec"
        stage(examples, model, libraries, directory)
        command = checker.command(
            dir=str(directory),
            module=str(directory / Path(model.module).name),
            config=str(directory / Path(model.path).name),
            workers=str(workers),
            **tools,
        )
        status, killed, seconds, cpu_seconds, rss_mb, output = measure(command, directory, timeout, memory_mb)
        generated, states, depth = parse_metrics(output)
        got = killed or verdict_of_status(status or 0, nonzero=checker.nonzero, output=output)
        names = violated(output) if got == "violation" else ()
        outcome = classify(
            model.expected,
            got,
            model.states,
            states,
            nonzero=checker.nonzero,
            other_status=model.status,
            got_status=status,
            other_names=model.violates,
            got_names=names,
        )
        trace = ""
        if outcome == "agree" and got == "violation" and status == 13:
            module = directory / Path(model.module).name
            tlc = lasso.tlc_command(tools.get("community", ""))
            trace = lasso.check(directory, module.stem, directory / Path(model.path).name, output, tlc, names)
            outcome = "bad trace" if trace == "invalid" else outcome
    return Run(
        model.path.removeprefix("specifications/").removesuffix(".cfg"),
        status,
        round(seconds, 3),
        round(cpu_seconds, 3),
        round(rss_mb, 1),
        states,
        outcome,
        "" if outcome == "agree" else "\n".join(output.splitlines()[-TAIL:]),
        generated=generated,
        depth=depth,
        got=got,
        violates=names,
        trace=trace,
    )


def named(found: list[Model], examples: Path) -> list[tuple[Model, Path, str]]:
    """Examples' models, each with its checkout and the name its results go by."""
    return [(m, examples, m.path.removeprefix("specifications/").removesuffix(".cfg")) for m in found]


def tier_models(tier: str, sources: Path) -> tuple[list[dict], list[tuple[Model, Path, str]]]:
    """The sources of corpora/<tier>.toml as its results name them, and its models, fetching each source into `sources`."""
    pinned, chosen = [], []
    for source in corpus.load(corpus.EXAMPLES.parent / f"{tier}.toml"):
        root = corpus.fetch(source, sources)
        repo = source.repo.rstrip("/").rsplit("/", 1)[-1]
        chosen += [(m, root, f"{repo}/{m.path.removesuffix('.cfg')}") for m in source.models]
        pinned.append({"repo": source.repo, "commit": source.commit, "license": source.license})
    return pinned, chosen


def run_models(
    checker: Checker,
    chosen: list[tuple[Model, Path, str]],
    libraries: list[Path],
    tools: dict[str, str],
    *,
    workers: int,
    timeout: float,
    memory_mb: float,
    budget: float = float("inf"),
) -> dict:
    """Check each model, given with its checkout and the name its result goes by, timing each run.

    It stops before a run that could end past `budget` seconds, and names the models not run.
    Returns what every result file of such runs holds.
    """
    runs = []
    start = time.monotonic()
    for i, (model, root, name) in enumerate(chosen, 1):
        limit = model.timeout or timeout
        if time.monotonic() - start + limit > budget:
            break
        result = replace(check(checker, model, root, libraries, tools, workers, limit, memory_mb), model=name)
        runs.append(result)
        print(f"[{i}/{len(chosen)}] {name}: {result.outcome} in {result.seconds:.2f} s", flush=True)
    return {
        "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
        "date": time.strftime("%Y-%m-%d"),
        "run": ci_run(),
        "workers": workers,
        "timeout": timeout,
        "memory_mb": memory_mb,
        "expected": {name: [m.expected, m.states] for m, _, name in chosen},
        "runs": [asdict(r) for r in runs],
        "unrun": [name for _, _, name in chosen[len(runs) :]],
    }


def write(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n")
    return path


def run(
    checker: Checker,
    examples: Path,
    libraries: list[Path],
    tools: dict[str, str],
    *,
    workers: int,
    timeout: float,
    memory_mb: float,
    max_runtime: str,
    only: str = "",
    out: Path | None = None,
) -> Path:
    """Check every model of the examples tier with the checker."""
    chosen = named(models(max_runtime, only), examples)
    data = run_models(checker, chosen, libraries, tools, workers=workers, timeout=timeout, memory_mb=memory_mb, budget=BUDGET)
    head = {
        "checker": checker.id,
        "revision": checker.revision(),
        "version": checker.version(),
        "tlc": tlc_revision(),
        "examples": examples.name.rsplit("-", 1)[-1][:12],
    }
    return write(out or RESULTS / "examples" / f"{checker.id}.json", head | data | {"max_runtime": max_runtime})


def run_tier(
    checker: Checker,
    tier: str,
    sources: Path,
    libraries: list[Path],
    tools: dict[str, str],
    *,
    timeout: float,
    memory_mb: float,
    out: Path = RESULTS,
) -> Path:
    """Check every model of corpora/<tier>.toml with the checker, fetching its sources into `sources`."""
    pinned, chosen = tier_models(tier, sources)
    data = run_models(checker, chosen, libraries, tools, workers=1, timeout=timeout, memory_mb=memory_mb)
    data["limits"] = {name: m.timeout or timeout for m, _, name in chosen}
    data["notes"] = {name: m.note for m, _, name in chosen if m.note}
    head = {
        "checker": checker.id,
        "revision": checker.revision(),
        "version": checker.version(),
        "tlc": tlc_revision(),
        "tier": tier,
        "sources": pinned,
    }
    return write(out / "corpus" / tier / f"{checker.id}.json", head | data)
