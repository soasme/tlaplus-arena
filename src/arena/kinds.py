"""The exit status each side of a campaign gives where both fail a module.

FuzzTLA records that a checker finds a violation, not which kind, and one code
for every evaluation error. So TLC's command line and the checker run again, on
the files FuzzTLA writes for each module where the two report a violation or
both reject, and outcome.classify compares their exit statuses.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .outcome import REJECTS, same_error, verdict_of_status, violated
from .registry import fuzztla

FAILURES = ("violation", *REJECTS)
Statuses = tuple[int, int, bool, tuple[str, ...], tuple[str, ...]]


def without_apalache(module: str) -> str:
    """The module as FuzzTLA gives it to a checker.

    It extends neither Apalache nor Variants, whose operators the arena's corpora do not use.
    """
    return re.sub(
        r"^EXTENDS (.*)$",
        lambda m: "EXTENDS " + ", ".join(n for n in m[1].split(", ") if n not in ("Apalache", "Variants")),
        module,
        count=1,
        flags=re.M,
    )


def command(preset: dict, directory: Path) -> list[str]:
    """The preset's command line on the module and configuration in `directory`."""
    values = {
        "dir": str(directory),
        "module": str(directory / "FuzzInput.tla"),
        "config": str(directory / "FuzzInput.cfg"),
        "cache": str(directory / "cache"),
        "workers": "1",
    }
    arguments = []
    for argument in preset["arguments"]:
        for name, value in values.items():
            argument = argument.replace("{" + name + "}", value)
        arguments.append(argument)
    return [preset["executable"], *arguments]


def tlc_command(directory: Path) -> list[str]:
    """TLC on the same files, with deadlock checking off as in every preset."""
    target = fuzztla() / "target"
    jars = ":".join(str(target / jar) for jar in ("tla2tools.jar", "gson.jar", "mailapi.jar"))
    # One short run per JVM: skip the optimising compiler and the parallel collector.
    java = ["java", "-XX:TieredStopAtLevel=1", "-XX:+UseSerialGC", "-cp", jars, "tlc2.TLC"]
    return [
        *java,
        "-fp",
        "0",
        "-seed",
        "0",
        "-workers",
        "1",
        "-deadlock",
        "-metadir",
        "states",
        "-config",
        "FuzzInput.cfg",
        "FuzzInput.tla",
    ]


def status(command: list[str], cwd: Path, timeout: float) -> tuple[int | None, str]:
    """The exit status, or None at the timeout, and the output."""
    try:
        run = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, ""
    return run.returncode, run.stdout.decode(errors="replace")


def rerun(printed: Path, preset: dict, timeout: float) -> list[tuple[int | None, str]]:
    """TLC's and the checker's exit status and output on one printed module."""
    module = without_apalache((printed / "FuzzInput.tla").read_text())
    config = (printed / "run1.cfg").read_text()
    runs = []
    for side in ("tlc", "checker"):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp).resolve()
            lines = preset.get("config_lines", []) if side == "checker" else []
            (directory / "FuzzInput.tla").write_text(module)
            (directory / "FuzzInput.cfg").write_text(config + "".join(f"{line}\n" for line in lines))
            run = tlc_command(directory) if side == "tlc" else command(preset, directory)
            runs.append(status(run, directory, timeout))
    return runs


def exit_statuses(
    corpus: Path, stages: dict[str, dict[str, tuple]], preset: dict, *, timeout: float, cpus: int
) -> tuple[dict[str, Statuses], int]:
    """TLC's and the checker's exit statuses, by entry hash, and how many could not be had.

    The third value is whether both outputs report one error (outcome.same_error), and the last
    two what each says is broken (outcome.violated).

    A status counts only where the rerun gives the verdict the campaign recorded.
    """
    same = {
        hash: (record["tlc"][0], record["generic"][4])
        for hash, record in stages.items()
        if "tlc" in record and "generic" in record and record["tlc"][0] == record["generic"][0] in FAILURES
    }
    if not same:
        return {}, 0
    with tempfile.TemporaryDirectory() as tmp:
        out, files = Path(tmp) / "printed", Path(tmp) / "files"
        files.write_text("".join(f"{corpus / directory / hash}.cbor\n" for hash, (_, directory) in same.items()))
        subprocess.run(
            [str(fuzztla() / "bin" / "fuzztla"), "print", f"--corpus={corpus}", f"--output-dir={out}", f"@{files}"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        with ThreadPoolExecutor(cpus) as pool:
            results = dict(zip(same, pool.map(lambda hash: rerun(out / hash, preset, timeout), same), strict=True))
    found = {
        hash: (tlc, got, same_error(tlc_output, output), violated(tlc_output), violated(output))
        for hash, ((tlc, tlc_output), (got, output)) in results.items()
        if tlc is not None
        and got is not None
        and {verdict_of_status(tlc), verdict_of_status(got, output=output)} == {same[hash][0]}
    }
    return found, len(same) - len(found)
