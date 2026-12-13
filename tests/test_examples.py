import json
import stat
import sys
from pathlib import Path

import pytest

from leaderboard.examples import check, measure, models
from leaderboard.registry import Checker


def examples(tmp_path):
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
        {"path": "specifications/Clock/Sym.cfg", "runtime": "00:00:01", "mode": "symbolic", "result": "success"},
        {"path": "specifications/Clock/Odd.cfg", "runtime": "00:00:01", "mode": "exhaustive search", "result": "unknown"},
    ]
    (spec / "manifest.json").write_text(
        json.dumps({"modules": [{"path": "specifications/Clock/Clock.tla", "features": [], "models": models}]})
    )
    return tmp_path / "Examples"


def fake(tmp_path, script):
    exe = tmp_path / "fake"
    exe.write_text("#!/bin/sh\n" + script)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return Checker(id="fake", name="Fake", repo="", language="sh", run=(str(exe), "-config", "{config}", "{module}"))


def test_models_keep_exhaustive_ones_with_a_result_in_time(tmp_path):
    found = models(examples(tmp_path), "00:01:00")
    assert [(m.path, m.expected, m.states) for m in found] == [("specifications/Clock/Clock.cfg", "pass", 12)]


def test_check_compares_result_and_states(tmp_path):
    root = examples(tmp_path)
    model = models(root, "00:01:00")[0]
    library = tmp_path / "lib"
    library.mkdir()
    (library / "Extra.tla").write_text("")
    (library / "TLC.tla").write_text("")
    right = fake(
        tmp_path,
        '[ -f "$(dirname "$4")/Extra.tla" ] && [ ! -f "$(dirname "$4")/TLC.tla" ] || exit 3\n'
        'echo "20 states generated, 12 distinct states found, 0 states left on queue."\n',
    )
    run = check(right, model, root, [library], {}, 1, 10, 8192)
    assert (run.model, run.status, run.states, run.outcome) == ("Clock/Clock", 0, 12, "agree")
    wrong = fake(tmp_path, 'echo "20 states generated, 13 distinct states found, 0 states left on queue."\n')
    assert check(wrong, model, root, [], {}, 1, 10, 8192).outcome == "state count"
    assert check(fake(tmp_path, "exit 12\n"), model, root, [], {}, 1, 10, 8192).outcome == "violation disputed"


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
