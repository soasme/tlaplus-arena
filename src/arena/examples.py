"""The real-specs track: check tlaplus/Examples' models and time them.

Each exhaustive-search model whose manifest records its result runs once with
the checker, TLC being one checker like the others. Each run is compared with
the result the manifest records, and the distinct states when it records them:
what the spec's authors and Examples' CI expect.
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
from dataclasses import asdict, dataclass
from pathlib import Path

from .outcome import classify, verdict_of_status
from .registry import RESULTS, Checker, ci_run

COUNTS = re.compile(r"([\d,]+) states? generated(?:\s*\([^)]*\))?,\s*([\d,]+) distinct states? found")
DEPTH = re.compile(r"The depth of the complete state graph search is ([\d,]+)\.")
PROGRESS_DEPTH = re.compile(r"Progress\((\d+)\)")
TAIL = 40  # lines of output kept from a run that does not agree
# The recorded results the track runs, each with the exit status TLC gives it.
EXPECTED = {"success": 0, "safety failure": 12, "liveness failure": 13}
# Models left out for every checker, each with its reason, which the site shows.
SKIP = {
    "specifications/ewd998/EWD998ChanTrace.cfg": (
        "It needs a setup Examples' CI gives it: its trace, named by the JSON variable, is written by another workflow first."
    ),
    "specifications/ewd840/EWD840_json.cfg": (
        "It uses TLCExt!Trace, which TLC removed in tlaplus/tlaplus 3ebc60ced (2026-12-12). "
        "The recorded result comes from an older TLC, and TLC now stops with an unknown operator."
    ),
}
# Modules every checker provides, which a library must not shadow.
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
class Model:
    path: str  # specifications/<spec>/<model>.cfg
    module: str  # specifications/<spec>/<module>.tla
    runtime: str  # hh:mm:ss on Examples' CI
    expected: str
    states: int | None
    status: int | None = None  # the exit status of the expected result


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


def parse_metrics(output: str) -> tuple[int | None, int | None, int | None]:
    """Generated states, distinct states, and depth from TLC-format statistics or progress lines."""
    counts = COUNTS.findall(output)
    generated, states = (int(counts[-1][0].replace(",", "")), int(counts[-1][1].replace(",", ""))) if counts else (None, None)
    depths = DEPTH.findall(output) or PROGRESS_DEPTH.findall(output)
    depth = int(depths[-1].replace(",", "")) if depths else None
    return generated, states, depth


def models(examples: Path, max_runtime: str, only: str = "") -> list[Model]:
    found = []
    for manifest in sorted(examples.glob("specifications/*/manifest.json")):
        for module in json.loads(manifest.read_text())["modules"]:
            for model in module["models"]:
                if (
                    model["mode"] == "exhaustive search"
                    and model["result"] in EXPECTED
                    and model["runtime"] != "unknown"
                    and model["runtime"] <= max_runtime
                    and only in model["path"]
                    and "action composition" not in module["features"]
                    and model["path"] not in SKIP
                ):
                    found.append(
                        Model(
                            model["path"],
                            module["path"],
                            model["runtime"],
                            verdict_of_status(EXPECTED[model["result"]]),
                            model.get("distinctStates"),
                            EXPECTED[model["result"]],
                        )
                    )
    return found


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


def measure(command: list[str], cwd: Path, timeout: float, memory_mb: float) -> tuple[int | None, str, float, float, float, str]:
    """Exit status, the limit the run was killed at ("" if none), wall and CPU seconds, peak resident MB, and output.

    A watchdog kills the run's process group when it outlives `timeout` or holds more than `memory_mb`.
    """
    with tempfile.TemporaryFile() as out:
        start = time.perf_counter()
        process = subprocess.Popen(command, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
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
    return status, "".join(killed), seconds, usage.ru_utime + usage.ru_stime, rss_mb, output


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
    outcome = classify(
        model.expected, got, model.states, states, nonzero=checker.nonzero, other_status=model.status, got_status=status
    )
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
    )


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
    """Check every model with the checker, timing each run."""
    chosen = models(examples, max_runtime, only)
    runs = []
    for i, model in enumerate(chosen, 1):
        result = check(checker, model, examples, libraries, tools, workers, timeout, memory_mb)
        runs.append(result)
        print(f"[{i}/{len(chosen)}] {result.model}: {result.outcome} in {result.seconds:.2f} s", flush=True)
    path = out or RESULTS / "examples" / f"{checker.id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "checker": checker.id,
                "revision": checker.revision(),
                "examples": examples.name.rsplit("-", 1)[-1][:12],
                "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
                "date": time.strftime("%Y-%m-%d"),
                "run": ci_run(),
                "workers": workers,
                "timeout": timeout,
                "memory_mb": memory_mb,
                "max_runtime": max_runtime,
                "expected": {m.path.removeprefix("specifications/").removesuffix(".cfg"): [m.expected, m.states] for m in chosen},
                "runs": [asdict(r) for r in runs],
            },
            indent=1,
        )
        + "\n"
    )
    return path
