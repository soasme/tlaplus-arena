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
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from .findings import all_findings
from .kinds import Statuses, exit_statuses
from .outcome import GROUP_OF, JUDGMENTS, OUTCOMES, VIOLATION_DISPUTES, classify, tally, verdict_of_status
from .registry import RESULTS, Checker, ci_run, fuzztla, tlc_revision

SAMPLES = 3
TECHNIQUES = ("pbt", "gbt", "mt")
QUERY = """
SELECT e.hash, e.directory, s.stage, s.verdict, s.code, s.detail, s.distinctStates
FROM entry e JOIN stage s ON s.entryId = e.id
WHERE s.stage IN ('tlc', 'generic', 'aggregator')
ORDER BY e.hash
"""


def verdict(verdict: str, code: int | None, report: str = "") -> tuple[str, int | None]:
    """The verdict of a FuzzTLA stage record, and its exit status where known.

    FuzzTLA records every exit status it does not list as a crash, TLC's 255 for
    a general error among them. The first line of the crash's `report` says which
    it was.
    """
    if verdict == "crashed":
        head = report.split("\n", 1)[0]
        status = re.search(r"exit(?:ed with)? status (\d+)", head)
        if "timed out" in head:
            return "timeout", None
        if "OutOfMemoryError" in report:
            return "out of memory", None
        if status and "StackOverflowError" not in report and verdict_of_status(int(status[1])) == "error":
            return "error", int(status[1])
        return "crash", None
    if verdict == "fail":
        # FuzzTLA's code for an error is its exit status, except 1, which is any error.
        return "unsupported" if code == 150 else "error", None if code == 1 else code
    return {"pass": ("pass", 0), "counterexample": ("violation", None)}[verdict]


def stages(database: Path) -> dict[str, dict[str, tuple]]:
    """Each entry's stages: verdict, exit status, distinct states, detail and directory."""
    out: dict[str, dict[str, tuple]] = {}
    with sqlite3.connect(database) as db:
        for hash, directory, stage, v, code, detail, states in db.execute(QUERY):
            report = ""
            if v == "crashed":
                path = database.parent / directory / f"{hash}.stacktrace"
                if path.exists():
                    report = path.read_text(errors="replace")
                    detail = detail or "\n".join(report.splitlines()[:5])
            got, status = verdict(v, code, report)
            # FuzzTLA records WarpSpec's exit 1 as a crash, or as an evaluation error on an integer overflow,
            # so the status is read from the diagnostics. WarpSpec can also name a decline and exit 255.
            output = f"{report}\n{detail or ''}"
            exited = re.search(r"exited with status (\d+)", output)
            if got == "error" and exited and verdict_of_status(int(exited[1]), output=output) == "unsupported":
                got, status = "unsupported", 1
            out.setdefault(hash, {})[stage] = (got, status, states, detail, directory)
    return out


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
    table["arguments"] = [*checker.flags, *table["arguments"]]
    table["apalache"] = False
    path = directory / f"{checker.id}.toml"
    path.write_text("[generic]\n" + "".join(f"{k} = {toml_value(v)}\n" for k, v in table.items()))
    return path


def configure(config: Path, *, entries: int, seed: int, timeout: int, cpus: int, checkers: str = '["tlc", "generic"]') -> None:
    """Set the campaign's settings in the config.toml that `fuzztla init` wrote."""
    text = config.read_text()
    settings: list[tuple[str, str, object]] = [
        ("seeds", "generator", seed),
        ("seeds", "tlc_fp", 0),
        ("seeds", "tlc_seed", 0),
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


def clears(outcome: str, judgment: str) -> bool:
    """Whether a finding against TLC takes a missed or false violation off the checker's count."""
    return outcome in VIOLATION_DISPUTES and judgment == "TLC defect"


def differing(status: int | None, other: int | None) -> bool:
    return status is not None and other is not None and status != other


def kind_pairs(pairs: list[tuple]) -> list[list]:
    """Modules by the two verdicts and exit statuses, most frequent first.

    Each row is TLC's verdict and status, the checker's verdict and status, and the modules.
    """
    return [[*pair, n] for pair, n in sorted(Counter(pairs).items(), key=lambda item: (-item[1], str(item[0])))]


def summarize(
    database: Path,
    nonzero: bool,
    judge: Callable[[str], str] = lambda _: "unresolved",
    statuses: dict[str, Statuses] | None = None,
) -> dict:
    """Counts per outcome and per judgment, entries left out, and samples of each dispute.

    `judge` maps an entry's hash to the judgment of its dispute. `excluded_verdicts`
    counts, for the entries left out because TLC gave no verdict, what the checker gave.
    `statuses` holds the exit statuses kinds.exit_statuses found for an entry.
    """
    outcomes, judged, cleared, pairs, same_pairs = [], [], 0, [], []
    excluded, samples = {"TLC crashed or timed out": 0, "not checked by both": 0}, {}
    excluded_verdicts: dict[str, dict[str, int]] = {}
    for hash, record in stages(database).items():
        if "tlc" not in record or "generic" not in record:
            excluded["not checked by both"] += 1
            continue
        tlc, tlc_status, tlc_states, tlc_detail, _ = record["tlc"]
        got, got_status, got_states, detail, directory = record["generic"]
        if tlc in ("crash", "timeout", "out of memory"):
            excluded["TLC crashed or timed out"] += 1
            gave = excluded_verdicts.setdefault(tlc, {})
            gave[got] = gave.get(got, 0) + 1
            continue
        tlc_status, got_status, same, tlc_names, got_names = (statuses or {}).get(hash, (tlc_status, got_status, False, (), ()))
        outcome = classify(
            tlc,
            got,
            tlc_states,
            got_states,
            nonzero=nonzero,
            other_status=tlc_status,
            got_status=got_status,
            same=same,
            other_names=tlc_names,
            got_names=got_names,
        )
        outcomes.append(outcome)
        if outcome == "kind differs":
            pairs.append((tlc, tlc_status, got, got_status))
        elif outcome == "agree" and not nonzero and differing(tlc_status, got_status):
            same_pairs.append((tlc, tlc_status, got, got_status))
        settled = judge(hash) if GROUP_OF[outcome] == "disputed" else ""
        if settled:
            judged.append(settled)
            cleared += clears(outcome, settled)
        if outcome != "agree" and len(samples.setdefault(outcome, [])) < SAMPLES:
            samples[outcome].append(
                {
                    "hash": hash,
                    "directory": directory,
                    "tlc": tlc,
                    "got": got,
                    "tlc_status": tlc_status,
                    "status": got_status,
                    "tlc_states": tlc_states,
                    "states": got_states,
                    "detail": detail or tlc_detail or "",
                    "judgment": settled,
                }
            )
    return {
        "counts": tally(outcomes),
        "judgments": {j: judged.count(j) for j in JUDGMENTS},
        "cleared": cleared,
        "kind_pairs": kind_pairs(pairs),
        "same_pairs": kind_pairs(same_pairs),
        "excluded": excluded,
        "excluded_verdicts": excluded_verdicts,
        "samples": {o: samples[o] for o in OUTCOMES if o in samples},
    }


def summarize_oracle(
    database: Path,
    *,
    stage: str,
    nonzero: bool,
    judge: Callable[[str], str] = lambda _: "unresolved",
    statuses: dict[str, Statuses] | None = None,
) -> dict:
    """Counts per outcome for oracle-backed campaigns (GBT graph oracle and MT metamorphic oracle).

    TLC checks the same modules. The oracle judges both together and accepts an
    evaluation error, so where it fails and the two differ, outcome.classify
    names the difference. Where TLC exits 255, FuzzTLA judges nothing, and
    TLC's error is what the checker is compared with.
    """
    outcomes, judged, cleared, pairs, same_pairs = [], [], 0, [], []
    excluded, samples = {"TLC crashed or timed out": 0, "not checked": 0, "not judged": 0}, {}
    for hash, record in stages(database).items():
        tlc = record.get("tlc")
        if tlc and tlc[0] in ("crash", "timeout", "out of memory"):
            excluded["TLC crashed or timed out"] += 1
            continue
        if stage not in record:
            excluded["not checked"] += 1
            continue
        got, got_status, got_states, detail, directory = record[stage]
        tlc_status = tlc[1] if tlc else None
        tlc_status, got_status, same, tlc_names, got_names = (statuses or {}).get(hash, (tlc_status, got_status, False, (), ()))
        differs = (
            classify(
                tlc[0],
                got,
                tlc[2],
                got_states,
                nonzero=nonzero,
                other_status=tlc_status,
                got_status=got_status,
                same=same,
                other_names=tlc_names,
                got_names=got_names,
            )
            if tlc
            else "agree"
        )
        if got in ("unsupported", "crash", "timeout", "out of memory"):
            outcome = "agree" if tlc and differs == "agree" else got
        elif "aggregator" not in record:
            if not tlc:
                excluded["not judged"] += 1
                continue
            outcome = differs
        elif record["aggregator"][0] == "pass" and differs != "kind differs":
            outcome = "agree"
        elif differs != "agree":
            outcome = differs
        elif got == "pass":
            outcome = "missed violation"
        elif got == "violation":
            outcome = "false violation"
        elif nonzero and got == "error":
            outcome = "unconfirmed"
        else:
            outcome = "error disputed"
        outcomes.append(outcome)
        if outcome == "kind differs" and tlc:
            pairs.append((tlc[0], tlc_status, got, got_status))
        elif outcome == "agree" and not nonzero and tlc and differing(tlc_status, got_status):
            same_pairs.append((tlc[0], tlc_status, got, got_status))
        settled = judge(hash) if GROUP_OF[outcome] == "disputed" else ""
        if settled:
            judged.append(settled)
            cleared += clears(outcome, settled)
        if outcome != "agree" and len(samples.setdefault(outcome, [])) < SAMPLES:
            samples[outcome].append(
                {
                    "hash": hash,
                    "directory": directory,
                    "tlc": "oracle",
                    "got": got,
                    "tlc_status": tlc_status,
                    "status": got_status,
                    "tlc_states": None,
                    "states": got_states,
                    "detail": detail or "",
                    "judgment": settled,
                }
            )
    return {
        "counts": tally(outcomes),
        "judgments": {j: judged.count(j) for j in JUDGMENTS},
        "cleared": cleared,
        "kind_pairs": kind_pairs(pairs),
        "same_pairs": kind_pairs(same_pairs),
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
    unchecked = set()
    for hash, record in stages(database).items():
        got, status = record.get(stage, ("", None))[:2]
        tlc = record.get("tlc", ("",))[0]
        # As classify counts it: a module TLC rejects too may be one the checker agrees on.
        if got == "unsupported" and classify(tlc, got, got_status=status) == "unsupported":
            unchecked.add(hash)
    with sqlite3.connect(database) as db:
        try:
            constructs = dict(db.execute("SELECT name, COUNT(DISTINCT entryId) FROM expr GROUP BY name ORDER BY 2 DESC, 1"))
            rows = db.execute(
                "SELECT s.entryId, e.hash FROM stage s JOIN entry e ON e.id = s.entryId WHERE s.stage = ?", (stage,)
            )
            ids = [id for id, hash in rows if hash in unchecked]
            unsupported = dict(
                db.execute(
                    f"""
                    SELECT name, COUNT(DISTINCT entryId)
                    FROM expr
                    WHERE entryId IN ({", ".join("?" * len(ids))})
                    GROUP BY name
                    ORDER BY 2 DESC, 1
                    """,
                    ids,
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
    checkers_cfg = '["tlc"]' if tlc_only else '["tlc", "generic"]'
    configure(corpus / "config.toml", entries=entries, seed=seed, timeout=timeout, cpus=max_cpus, checkers=checkers_cfg)
    fuzztla_run("run", f"--corpus={corpus}", f"--max-cpus={max_cpus}")
    database = corpus / "corpus.sqlite"
    fuzztla_run("export-db", f"--corpus={corpus}", f"--output={database}", "--force")
    issues = triage(corpus)
    findings = {Path(f["path"]).name: f["labels"] for f in all_findings()}
    stage = "tlc" if tlc_only else "generic"
    # A checker that exits 1 for every failure has no kinds to compare, nor has TLC against itself.
    statuses, unknown = {}, 0
    if not (checker.nonzero or tlc_only):
        table = tomllib.loads((corpora / f"{checker.id}.toml").read_text())["generic"]
        statuses, unknown = exit_statuses(corpus, stages(database), table, timeout=timeout, cpus=max_cpus)

    def judge(h: str) -> str:
        return judgment(issues.get(h, "NEW"), checker.findings, findings)

    if how == "pbt":
        summary = summarize(database, checker.nonzero, judge, statuses)
    else:
        summary = summarize_oracle(database, stage=stage, nonzero=checker.nonzero, judge=judge, statuses=statuses)
    summary["unknown_kinds"] = unknown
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
                "version": checker.version(),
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
