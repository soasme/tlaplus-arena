import json

from arena import report, site, timing
from arena.registry import load


def test_merge_shards_joins_the_jobs_and_keeps_the_fewest_rounds(tmp_path):
    for shard, (model, rounds) in enumerate((("a", 3), ("b", 2))):
        directory = tmp_path / "shards" / f"scaling-{shard}"
        directory.mkdir(parents=True)
        result = {
            "checker": "c",
            "fixed_models": 6,
            "rounds": rounds,
            "runs": [{"model": model, "round": i} for i in range(rounds)],
        }
        (directory / "c.json").write_text(json.dumps(result))
    timing.merge_shards(tmp_path / "shards", tmp_path / "out")
    merged = json.loads((tmp_path / "out" / "c.json").read_text())
    assert merged["rounds"] == 2 and [(r["model"], r["round"]) for r in merged["runs"]] == [
        ("a", 0),
        ("a", 1),
        ("b", 0),
        ("b", 1),
    ]


def test_shards_cover_each_model_once():
    names = {str(i) for i in range(10)}
    parts = [timing.shard(names, i, 3) for i in range(3)]
    assert set().union(*parts) == names and sum(map(len, parts)) == len(names)


def test_untimed_names_the_checkers_that_solve_too_few_but_some(tmp_path):
    (tmp_path / "examples").mkdir()
    for id, solved in (("manyan", 10), ("tlac", 8), ("apalache", 0)):
        runs = [{"model": str(i), "outcome": "agree" if i < solved else "unsupported"} for i in range(10)]
        data = {"runs": runs, "expected": {str(i): ["pass"] for i in range(10)}}
        (tmp_path / "examples" / f"{id}.json").write_text(json.dumps(data))
    assert timing.untimed(tmp_path, load()) == ["tlac"]
    assert timing.solves(tmp_path)["tlac"] == {str(i) for i in range(8)}


def test_the_report_shows_a_checker_under_90_percent_beside_tlc(tmp_path):
    models = [str(i) for i in range(10)]
    (tmp_path / "examples").mkdir()
    for id, solved in (("tlc", 10), ("tlac", 5)):
        runs = [
            {
                "model": m,
                "outcome": "agree" if int(m) < solved else "unsupported",
                "seconds": 9.0,
                "cpu_seconds": 9.0,
                "rss_mb": 1,
            }
            for m in models
        ]
        data = {"runs": runs, "expected": {m: ["pass"] for m in models}}
        (tmp_path / "examples" / f"{id}.json").write_text(json.dumps(data))
    own = tmp_path / "timing-own" / "tlac"
    own.mkdir(parents=True)
    for id, cpu in (("tlc", 2.0), ("tlac", 1.0)):
        runs = [
            {"model": m, "outcome": "agree", "seconds": cpu, "cpu_seconds": cpu, "rss_mb": 1, "round": n}
            for m in models[:5]
            for n in range(3)
        ]
        (own / f"{id}.json").write_text(json.dumps({"runs": runs, "rounds": 3}))
    data = report.load(tmp_path)
    cell = site.report_timing(load()["tlac"], data, {}, {}, 0)
    assert "not ranked: 5.0 s, TLC 10.0 s, on 5 models, 3 rounds" in cell


def test_the_report_says_why_a_checker_has_no_times():
    data = {"examples": {"apalache": {"runs": [{"model": "a", "outcome": "unsupported"}], "expected": {"a": ["pass"]}}}}
    checkers = load()
    assert "0 of the real specs: its type checker" in site.report_timing(checkers["apalache"], data, {}, {}, 0)
    assert site.NOT_RUNNABLE in site.report_timing(checkers["bboxy450-tlc"], data, {}, {}, 0)
