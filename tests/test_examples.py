import json
import stat
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from arena import corpus, report, timing
from arena.corpus import Model
from arena.examples import check, measure, models, parse_metrics, run_models, run_tier
from arena.registry import Checker


def examples(tmp_path, monkeypatch):
    """A fake Examples checkout, with the tier written from it as the one the arena reads."""
    spec = tmp_path / "Examples" / "specifications" / "Clock"
    spec.mkdir(parents=True)
    (spec / "Clock.tla").write_text("---- MODULE Clock ----\n====\n")
    (spec / "Clock.cfg").write_text("INIT Init\n")
    models = [
        {
            "path": "specifications/Clock/Clock.cfg",
            "runtime": "00:00:01",
            "mode": "exhaustive search",
            "result": "success",
            "distinctStates": 12,
        },
        {"path": "specifications/Clock/Slow.cfg", "runtime": "01:00:00", "mode": "exhaustive search", "result": "success"},
        {"path": "specifications/Clock/Left.cfg", "runtime": "00:00:01", "mode": "exhaustive search", "result": "success"},
        {"path": "specifications/Clock/Sym.cfg", "runtime": "00:00:01", "mode": "symbolic", "result": "success"},
        {"path": "specifications/Clock/Odd.cfg", "runtime": "00:00:01", "mode": "exhaustive search", "result": "unknown"},
    ]
    (spec / "manifest.json").write_text(
        json.dumps({"modules": [{"path": "specifications/Clock/Clock.tla", "features": [], "models": models}]})
    )
    root = tmp_path / "Examples"
    lines = corpus.from_examples(root, {"specifications/Clock/Left.cfg": "why"})
    tier = tmp_path / "tier.toml"
    tier.write_text('[[source]]\nrepo = "r"\ncommit = "c"\nlicense = "MIT"\nmodels = [\n' + "\n".join(lines) + "\n]\n")
    monkeypatch.setattr(corpus, "EXAMPLES", tier)
    return root


def fake(tmp_path, script):
    exe = tmp_path / "fake"
    exe.write_text("#!/bin/sh\n" + script)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return Checker(id="fake", name="Fake", repo="", language="sh", run=(str(exe), "-config", "{config}", "{module}"))


def test_models_keep_exhaustive_ones_with_a_result_in_time(tmp_path, monkeypatch):
    examples(tmp_path, monkeypatch)
    found = models("00:01:00")
    assert [(m.path, m.expected, m.states) for m in found] == [("specifications/Clock/Clock.cfg", "pass", 12)]
    assert [m.path for m in models("99:99:99")] == ["specifications/Clock/Clock.cfg", "specifications/Clock/Slow.cfg"]


def test_check_compares_result_and_states(tmp_path, monkeypatch):
    root = examples(tmp_path, monkeypatch)
    model = models("00:01:00")[0]
    library = tmp_path / "lib"
    library.mkdir()
    (library / "Extra.tla").write_text("")
    (library / "TLC.tla").write_text("")
    right = fake(
        tmp_path,
        '[ -f "$(dirname "$4")/Extra.tla" ] && [ ! -f "$(dirname "$4")/TLC.tla" ] || exit 3\n'
        'echo "20 states generated, 12 distinct states found, 0 states left on queue."\n'
        'echo "The depth of the complete state graph search is 5."\n',
    )
    run = check(right, model, root, [library], {}, 1, 10, 8192)
    assert (run.model, run.status, run.generated, run.states, run.depth, run.outcome) == ("Clock/Clock", 0, 20, 12, 5, "agree")
    wrong = fake(tmp_path, 'echo "20 states generated, 13 distinct states found, 0 states left on queue."\n')
    assert check(wrong, model, root, [], {}, 1, 10, 8192).outcome == "state count"
    assert check(fake(tmp_path, "exit 12\n"), model, root, [], {}, 1, 10, 8192).outcome == "false violation"
    liveness = replace(model, expected="violation", status=13)
    assert check(fake(tmp_path, "exit 13\n"), liveness, root, [], {}, 1, 10, 8192).outcome == "agree"
    assert check(fake(tmp_path, "exit 12\n"), liveness, root, [], {}, 1, 10, 8192).outcome == "kind differs"


def test_measure_kills_at_the_timeout(tmp_path):
    status, killed, seconds, _, _, _ = measure(["sh", "-c", "sleep 5 & wait"], tmp_path, 0.3, 8192)
    assert (status, killed) == (None, "timeout") and seconds < 3
    status, killed, _, _, rss, output = measure(["sh", "-c", "echo hi; exit 7"], tmp_path, 5, 8192)
    assert (status, killed, output) == (7, "", "hi\n") and rss > 0


def test_measure_counts_cpu_time_not_waiting(tmp_path):
    _, _, seconds, cpu, _, _ = measure(["sh", "-c", "sleep 0.5"], tmp_path, 5, 8192)
    assert seconds >= 0.5 and cpu < 0.2


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="the memory cap reads /proc")
def test_measure_kills_at_the_memory_cap(tmp_path):
    hog = [sys.executable, "-c", "import time; x = bytearray(200 * 2**20); time.sleep(5)"]
    status, killed, seconds, _, _, _ = measure(hog, tmp_path, 10, 100)
    assert (status, killed) == (None, "out of memory") and seconds < 3


def test_parse_metrics_reads_summary_and_progress_lines():
    summary = (
        "Progress(4) at 2026-12-12 09:00:00: 1,500 states generated (1,500 s/min), "
        "400 distinct states found (400 ds/min), 50 states left on queue.\n"
        "2000 states generated, 500 distinct states found, 0 states left on queue.\n"
        "The depth of the complete state graph search is 7.\n"
    )
    assert parse_metrics(summary) == (2000, 500, 7)

    progress_only = (
        "Progress(22) at 2026-12-12 09:43:00: 1,656,455,190 states generated (47,591,041 s/min), "
        "305,344,222 distinct states found (8,428,744 ds/min), 138,463,960 states left on queue.\n"
    )
    assert parse_metrics(progress_only) == (1656455190, 305344222, 22)

    assert parse_metrics("  Reachable states: 12\n  Max depth: 4\n") == (None, None, None)


def test_timing_takes_turns_and_keeps_every_round(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    monkeypatch.setattr(Checker, "revision", lambda self: "r1")
    monkeypatch.setattr(timing, "tlc_revision", lambda: "t1")
    root = examples(tmp_path, monkeypatch)
    log = tmp_path / "log"
    checkers = []
    for id in ("a", "b"):
        (tmp_path / id).mkdir()
        script = f'echo {id} >> {log}\necho "20 states generated, 12 distinct states found"\n'
        checkers.append(Checker(id=id, name=id, repo="", language="sh", run=fake(tmp_path / id, script).run))
    chosen = timing.examples_models(root, {"Clock/Clock"})
    directory = timing.run(
        "timing", checkers, chosen, (1,), [], {}, about={}, timeout=10, memory_mb=8192, rounds=3, out=tmp_path / "results"
    )
    assert log.read_text().split() == ["a", "b", "b", "a", "a", "b"]
    data = json.loads((directory / "b.json").read_text())
    assert (
        data["rounds"] == 3
        and data["tlc"] == "t1"
        and [(r["round"], r["outcome"]) for r in data["runs"]]
        == [
            (0, "agree"),
            (1, "agree"),
            (2, "agree"),
        ]
    )


def test_a_tier_fetches_each_source_at_its_commit(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    monkeypatch.setattr(Checker, "revision", lambda self: "r1")
    monkeypatch.setattr("arena.examples.tlc_revision", lambda: "t1")
    monkeypatch.setattr(timing, "tlc_revision", lambda: "t1")
    spec = tmp_path / "upstream"
    spec.mkdir()
    (spec / "Clock.tla").write_text("---- MODULE Clock ----\n====\n")
    (spec / "Clock.cfg").write_text("INIT Init\n")
    git = ["git", "-C", str(spec), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for arguments in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "spec"]):
        subprocess.run([*git, *arguments], check=True)
    commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    (tmp_path / "examples.toml").write_text("")
    (tmp_path / "clocks.toml").write_text(
        f'[[source]]\nrepo = "{spec}"\ncommit = "{commit}"\nlicense = "MIT"\n'
        'models = [{ config = "Clock.cfg", module = "Clock.tla", runtime = "00:00:01", status = 0, states = 12 }]\n'
    )
    monkeypatch.setattr(corpus, "EXAMPLES", tmp_path / "examples.toml")
    checker = fake(tmp_path, 'echo "20 states generated, 12 distinct states found"\n')
    path = run_tier(checker, "clocks", tmp_path / "sources", [], {}, timeout=10, memory_mb=8192, out=tmp_path / "results")
    data = json.loads(path.read_text())
    assert path == tmp_path / "results" / "corpus" / "clocks" / "fake.json"
    assert [(r["model"], r["outcome"]) for r in data["runs"]] == [("upstream/Clock", "agree")]
    assert data["sources"] == [{"repo": str(spec), "commit": commit, "license": "MIT"}]
    times = timing.tier(
        "clocks",
        {"fake": checker},
        tmp_path / "sources",
        [],
        {},
        timeout=10,
        memory_mb=8192,
        rounds=2,
        results=tmp_path / "results",
    )
    assert times == tmp_path / "results" / "corpus-timing" / "clocks"
    timed = json.loads((times / "fake.json").read_text())
    assert [(r["model"], r["round"], r["outcome"]) for r in timed["runs"]] == [("upstream/Clock", n, "agree") for n in (0, 1)]


def test_a_tier_gives_a_model_ten_times_tlcs_runtime_where_that_passes_the_default():
    for path in corpus.EXAMPLES.parent.glob("*.toml"):
        if path == corpus.EXAMPLES:
            continue
        for model in (m for source in corpus.load(path) for m in source.models):
            hours, minutes, seconds = map(int, model.runtime.split(":"))
            limit = 10 * (3600 * hours + 60 * minutes + seconds)
            assert model.timeout == (limit if limit > 300 else None), (path.name, model.config)


def test_a_refused_fetch_is_tried_again(tmp_path, monkeypatch):
    statuses, waits = [128, 0], []
    monkeypatch.setattr(corpus.subprocess, "run", lambda command, **_: subprocess.CompletedProcess(command, statuses.pop(0)))
    monkeypatch.setattr(corpus.time, "sleep", waits.append)
    corpus.git(tmp_path, "fetch", waits=(30, 120))
    assert statuses == [] and waits == [30]


def test_a_run_stops_before_a_model_that_could_end_past_its_budget():
    chosen = [(Model("M.cfg", "M.tla", "00:00:01", "pass", None), Path("."), "M")]
    data = run_models(None, chosen, [], {}, workers=1, timeout=300, memory_mb=1, budget=299)  # type: ignore[arg-type]
    assert data["runs"] == [] and data["unrun"] == ["M"]
    assert report.timed(data) is False
