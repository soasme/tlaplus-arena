from arena import examples, repeat, report
from arena.examples import Model, Run
from arena.registry import Checker


def one(got, status, states):
    return Run("m", status, 0, 0, 0, states, "agree", "", got=got)


def test_a_result_is_the_verdict_its_status_and_only_a_passs_states():
    assert repeat.result(one("pass", 0, 12)) == ("pass", 0, 12)
    assert repeat.result(one("violation", 12, 9)) == ("violation", 12, None)


def test_shares_compare_every_run_with_the_usual_one_worker_result():
    data = {
        "workers": [1, 4],
        "models": [
            {"model": "same", "skipped": "", "runs": {"1": [["pass", 0, 5, 3]], "4": [["pass", 0, 5, 3]]}},
            {
                "model": "lost",
                "skipped": "",
                "runs": {"1": [["pass", 0, 7, 3]], "4": [["pass", 0, 6, 1], ["pass", 0, 7, 2]]},
            },
            {"model": "error", "skipped": "", "runs": {"1": [["error", 75, None, 3]], "4": [["error", 255, None, 3]]}},
            {"model": "slow", "skipped": "timeout with 1 worker", "runs": {"1": [["timeout", None, None, 1]]}},
        ],
    }
    s = report.repeatability(data)
    assert s["shares"] == {1: [9, 9], 4: [8, 9]}
    assert [m["model"] for m in s["differed"]] == ["lost"]
    assert s["skipped"] == [("slow", "timeout with 1 worker")]


def test_a_one_worker_model_counts_with_1_worker_only():
    runs = {"1": [["violation", 12, None, 2]], "4": [["violation", 10, None, 2]]}
    data = {"workers": [1, 4], "models": [{"model": "DieHard/MCDieHardest", "runs": runs, "skipped": ""}]}
    s = report.repeatability(data, one_worker={"DieHard/MCDieHardest": "why"})
    assert s["shares"] == {1: [2, 2], 4: [0, 0]} and s["differed"] == []
    assert [model for model, _ in s["single"]] == ["DieHard/MCDieHardest"]


def test_run_counts_results_by_worker_count_and_skips_what_one_worker_cannot_finish(tmp_path, monkeypatch):
    monkeypatch.setattr(repeat, "tlc_revision", lambda: "t1")
    models = [(Model(f"{name}.cfg", f"{name}.tla", "00:00:01", "pass", None), tmp_path) for name in ("Flaky", "Slow")]
    monkeypatch.setattr(repeat, "models", lambda *_: models)

    def check(checker, model, root, libraries, tools, workers, timeout, memory_mb):
        if model.path == "Slow.cfg":
            return one("timeout", None, None)
        return one("pass", 0, 6 if workers == 8 else 7)

    monkeypatch.setattr(repeat.examples, "check", check)
    checker = Checker(id="fake", name="Fake", repo="", language="sh")
    arguments = dict(runs=2, shard=0, shards=1, budget=60, timeout=1, memory_mb=1, max_runtime="00:01:00", out=tmp_path)
    repeat.run(checker, tmp_path, [], {}, **arguments)
    data = report.load(tmp_path)["repeatability"]["fake"]
    assert data["models"][0] == {
        "model": "Flaky",
        "runs": {"1": [["pass", 0, 7, 2]], "4": [["pass", 0, 7, 2]], "8": [["pass", 0, 6, 2]]},
        "skipped": "",
    }
    assert data["models"][1]["skipped"] == "timeout with 1 worker"
    assert report.repeatability(data)["shares"][8] == [0, 2]

    repeat.run(checker, tmp_path, [], {}, **arguments | {"budget": 0})
    assert [m["skipped"] for m in report.load(tmp_path)["repeatability"]["fake"]["models"]] == ["the job ran out of time"] * 2


def test_assumes_workers_follows_extends_and_reads_assumptions_only(tmp_path):
    (tmp_path / "Base.tla").write_text('---- MODULE Base ----\nASSUME /\\ TRUE\n       /\\ TLCGet("config").worker = 1\n====\n')
    (tmp_path / "MC.tla").write_text("---- MODULE MC ----\nEXTENDS Naturals, Base\n====\n")
    (tmp_path / "Said.tla").write_text(
        '---- MODULE Said ----\n(* ASSUME TLCGet("config").worker = 1 *)\nASSUME TRUE\n\nW == TLCGet("config").worker\n====\n'
    )
    assert examples.assumes_workers(tmp_path / "MC.tla")
    assert not examples.assumes_workers(tmp_path / "Said.tla")
