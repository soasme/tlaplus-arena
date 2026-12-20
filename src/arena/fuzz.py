"""The conformance track: a FuzzTLA campaign of TLC and one checker.

Every checker gets a fresh `pbt` corpus with the same seed and settings, no
mutation feedback and no known-defect quarantine, so each sees the same
stream of generated modules. Generated modules extend no Apalache module, as
most checkers read none. Each entry's two verdicts are compared by
outcome.classify, and FuzzTLA's triager says how each dispute was settled.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import re
import sqlite3
import subprocess
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

from .findings import all_findings
from .outcome import GROUP_OF, JUDGMENTS, OUTCOMES, classify, tally
from .registry import RESULTS, Checker, ci_run, fuzztla, tlc_revision

SAMPLES = 3
TECHNIQUES = ("pbt", "gbt", "mt")
QUERY = """
SELECT e.hash, e.directory, s.stage, s.verdict, s.code, s.detail, s.distinctStates
FROM entry e JOIN stage s ON s.entryId = e.id
WHERE s.stage IN ('tlc', 'generic', 'aggregator')
ORDER BY e.hash
"""


def verdict(verdict: str, code: int | None, detail: str | None) -> str:
    """The verdict of a FuzzTLA stage record."""
    if verdict == "crashed":
        return "timeout" if detail and "timed out" in detail else "crash"
    if verdict == "fail":
        return "unsupported" if code == 150 else "error"
    return {"pass": "pass", "counterexample": "violation"}[verdict]


def toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    return json.dumps(value)


def preset(checker: Checker, directory: Path) -> Path:
    """The checker's preset with absolute paths and no Apalache modules."""
    source = fuzztla() / checker.preset
    table = tomllib.loads(source.read_text())["generic"]
    table["executable"] = str((source.parent / table["executable"]).resolve())
    if "files" in table:
        table["files"] = [str((source.parent / f).resolve()) for f in table["files"]]
    table["apalache"] = False
    path = directory / f"{checker.id}.toml"
    path.write_text("[generic]\n" + "".join(f"{k} = {toml_value(v)}\n" for k, v in table.items()))
    return path


def configure(config: Path, *, entries: int, seed: int, timeout: int, cpus: int, checkers: str = '["tlc", "generic"]') -> None:
    """Set the campaign's settings in the config.toml that `fuzztla init` wrote."""
    text = config.read_text()
    settings: list[tuple[str, str, object]] = [
        ("seeds", "generator", seed),
        ("seeds", "tlc_fp", seed % 131),
        ("seeds", "tlc_seed", seed),
        ("workflow", "max_entries", entries),
        ("workflow", "checkers", checkers),
        ("workflow.inputs", "known_defects", "[]"),
        ("mutator", "feedback_ratio", 0.0),
        ("workflow.tlc", "timeout_sec", timeout),
    ]
    if '"tlc"' not in checkers:
        settings.append(("mutator", "enabled", "false"))
    if '"generic"' in checkers:
        settings.extend(
            [
                ("workflow.generic", "timeout_sec", timeout),
                # No cgroup memory limit: it needs a systemd user manager, which CI runners lack.
                ("workflow.generic", "max_heap_mb", 0),
                ("workflow.generic", "workers", cpus),
            ]
        )
    for table, key, value in settings:
        # The key's line in its table: after the header, before the next one.
        pattern = rf"(^\[{re.escape(table)}\]\n(?:(?!\[).*\n)*?){key} = .*$"
        text, n = re.subn(pattern, rf"\g<1>{key} = {value}", text, count=1, flags=re.M)
        assert n, f"config.toml has no {key} in [{table}]"
    config.write_text(text)


def fuzztla_run(*args: str) -> str:
    return subprocess.run([str(fuzztla() / "bin" / "fuzztla"), *args], check=True, text=True, stdout=subprocess.PIPE).stdout


def judgment(document: str, checker_labels: tuple[str, ...], findings: dict[str, list[str]]) -> str:
    """How FuzzTLA's triager settled a dispute, from the document it names.

    A finding is a defect of the tools it is labelled with; a conformance
    document records a known difference; NEW and STATE_COUNT are not settled.
    """
    labels = set(findings.get(document, ()))
    if labels & set(checker_labels):
        return "checker defect"
    if labels & {"tlc", "sany"}:
        return "TLC defect"
    if document.endswith(".md") and document not in findings:
        return "documented difference"
    return "unresolved"


def summarize(database: Path, nonzero: bool, judge: Callable[[str], str] = lambda _: "unresolved") -> dict:
    """Counts per outcome and per judgment, entries left out, and samples of each dispute.

    `judge` maps an entry's hash to the judgment of its dispute.
    """
    stages: dict[str, dict[str, tuple]] = {}
    with sqlite3.connect(database) as db:
        for hash, directory, stage, v, code, detail, states in db.execute(QUERY):
            stages.setdefault(hash, {})[stage] = (verdict(v, code, detail), states, detail, directory)
    outcomes, judged = [], []
    excluded, samples = {"TLC crashed or timed out": 0, "not checked by both": 0}, {}
    for hash, record in stages.items():
        if "tlc" not in record or "generic" not in record:
            excluded["not checked by both"] += 1
            continue
        (tlc, tlc_states, tlc_detail, _), (got, got_states, detail, directory) = record["tlc"], record["generic"]
        if tlc in ("crash", "timeout"):
            excluded["TLC crashed or timed out"] += 1
            continue
        outcome = classify(tlc, got, tlc_states, got_states, nonzero=nonzero)
        outcomes.append(outcome)
        settled = judge(hash) if GROUP_OF[outcome] == "disputed" else ""
        if settled:
            judged.append(settled)
        if outcome != "agree" and len(samples.setdefault(outcome, [])) < SAMPLES:
            samples[outcome].append(
                {
                    "hash": hash,
                    "directory": directory,
                    "tlc": tlc,
                    "got": got,
                    "tlc_states": tlc_states,
                    "states": got_states,
                    "detail": detail or tlc_detail or "",
                    "judgment": settled,
                }
            )
    return {
        "counts": tally(outcomes),
        "judgments": {j: judged.count(j) for j in JUDGMENTS},
        "excluded": excluded,
        "samples": {o: samples[o] for o in OUTCOMES if o in samples},
    }


def summarize_oracle(
    database: Path,
    *,
    stage: str,
    nonzero: bool,
    judge: Callable[[str], str] = lambda _: "unresolved",
) -> dict:
    """Counts per outcome for oracle-backed campaigns (GBT graph oracle and MT metamorphic oracle)."""
    stages: dict[str, dict[str, tuple]] = {}
    with sqlite3.connect(database) as db:
        for hash, directory, s, v, code, detail, states in db.execute(QUERY):
            stages.setdefault(hash, {})[s] = (verdict(v, code, detail), states, detail, directory)
    outcomes, judged = [], []
    excluded, samples = {"not checked": 0, "not judged": 0}, {}
    for hash, record in stages.items():
        if stage not in record:
            excluded["not checked"] += 1
            continue
        got, got_states, detail, directory = record[stage]
        if got in ("unsupported", "crash", "timeout"):
            outcome = got
        elif "aggregator" not in record:
            excluded["not judged"] += 1
            continue
        elif record["aggregator"][0] == "pass":
            outcome = "agree"
        elif got == "pass":
            outcome = "missed violation"
        elif got == "violation":
            outcome = "false violation"
        elif nonzero and got == "error":
            outcome = "unconfirmed"
        else:
            outcome = "error disputed"
        outcomes.append(outcome)
        settled = judge(hash) if GROUP_OF[outcome] == "disputed" else ""
        if settled:
            judged.append(settled)
        if outcome != "agree" and len(samples.setdefault(outcome, [])) < SAMPLES:
            samples[outcome].append(
                {
                    "hash": hash,
                    "directory": directory,
                    "tlc": "oracle",
                    "got": got,
                    "tlc_states": None,
                    "states": got_states,
                    "detail": detail or "",
                    "judgment": settled,
                }
            )
    return {
        "counts": tally(outcomes),
        "judgments": {j: judged.count(j) for j in JUDGMENTS},
        "excluded": excluded,
        "samples": {o: samples[o] for o in OUTCOMES if o in samples},
    }


def corpus_id(database: Path) -> str:
    """Content-addressed digest of the sorted distinct module hashes in a corpus database."""
    with sqlite3.connect(database) as db:
        hashes = [row[0] for row in db.execute("SELECT DISTINCT hash FROM entry ORDER BY hash")]
    return hashlib.sha256("\n".join(hashes).encode()).hexdigest()[:12] if hashes else ""


def corpus_profile(database: Path, *, stage: str = "generic") -> dict:
    """Corpus construct counts and how many modules using each construct the checker marked unsupported."""
    with sqlite3.connect(database) as db:
        try:
            constructs = dict(db.execute("SELECT name, COUNT(DISTINCT entryId) FROM expr GROUP BY name ORDER BY 2 DESC, 1"))
            unsupported = dict(
                db.execute(
                    """
                    SELECT e.name, COUNT(DISTINCT e.entryId)
                    FROM expr e
                    JOIN stage s ON s.entryId = e.entryId
                    WHERE s.stage = ? AND s.verdict = 'fail' AND s.code = 150
                    GROUP BY e.name
                    ORDER BY 2 DESC, 1
                    """,
                    (stage,),
                )
            )
        except sqlite3.OperationalError:
            return {}
    return {"constructs": constructs, "unsupported": unsupported}


def triage(corpus: Path) -> dict[str, str]:
    """The document FuzzTLA's triager names for each disagreement, by entry hash."""
    subprocess.run(
        [
            "uv",
            "run",
            "--quiet",
            "--no-project",
            "--with",
            "cbor2==5.7.1",
            "python",
            "-I",
            str(fuzztla() / "script" / "triager.py"),
            str(corpus),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    with open(corpus / "03aggregator-fail-triage.csv") as f:
        return {row["entry_hash"]: row["issue"] for row in csv.DictReader(f)}


def run(
    checker: Checker,
    corpora: Path,
    *,
    entries: int,
    seed: int,
    timeout: int,
    max_cpus: int,
    how: str = "pbt",
) -> Path:
    corpus = corpora / f"{how}-{checker.id}" if how != "pbt" else corpora / checker.id
    corpora.mkdir(parents=True, exist_ok=True)
    tlc_only = how != "pbt" and checker.id == "tlc"
    init_args = ["init", f"--how={how}", f"--corpus={corpus}"]
    if not tlc_only:
        init_args.append(f"--generic={preset(checker, corpora)}")
    fuzztla_run(*init_args)
    checkers_cfg = '["tlc", "generic"]' if how == "pbt" else ('["tlc"]' if tlc_only else '["generic"]')
    configure(corpus / "config.toml", entries=entries, seed=seed, timeout=timeout, cpus=max_cpus, checkers=checkers_cfg)
    fuzztla_run("run", f"--corpus={corpus}", f"--max-cpus={max_cpus}")
    database = corpus / "corpus.sqlite"
    fuzztla_run("export-db", f"--corpus={corpus}", f"--output={database}", "--force")
    issues = triage(corpus)
    findings = {Path(f["path"]).name: f["labels"] for f in all_findings()}
    stage = "tlc" if tlc_only else "generic"
    if how == "pbt":
        summary = summarize(database, checker.nonzero, lambda h: judgment(issues.get(h, "NEW"), checker.findings, findings))
    else:
        summary = summarize_oracle(
            database,
            stage=stage,
            nonzero=checker.nonzero,
            judge=lambda h: judgment(issues.get(h, "NEW"), checker.findings, findings),
        )
    corpus_info = corpus_profile(database, stage=stage)
    for outcome_samples in summary["samples"].values():
        for sample in outcome_samples:
            entry = corpus / sample.pop("directory") / f"{sample['hash']}.cbor"
            sample["module"] = fuzztla_run("print", f"--corpus={corpus}", str(entry))
            sample["document"] = issues.get(sample["hash"], "")
    commit = subprocess.run(
        ["git", "-C", str(fuzztla()), "rev-parse", "--short=12", "HEAD"], text=True, stdout=subprocess.PIPE, check=True
    ).stdout.strip()
    track = "conformance" if how == "pbt" else how
    path = RESULTS / track / f"{checker.id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "checker": checker.id,
                "how": how,
                "revision": checker.revision(),
                "fuzztla": commit,
                "tlc": tlc_revision(),
                "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
                "date": time.strftime("%Y-%m-%d"),
                "run": ci_run(),
                "entries": entries,
                "seed": seed,
                "timeout": timeout,
                "corpus_id": corpus_id(database),
                "corpus": corpus_info,
                **summary,
            },
            indent=1,
        )
        + "\n"
    )
    return path
