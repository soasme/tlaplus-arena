import json

from arena import timing
from arena.registry import load


def test_merge_scaling_joins_the_jobs_and_keeps_the_fewest_rounds(tmp_path):
    for shard, (model, rounds) in enumerate((("a", 3), ("b", 2))):
        directory = tmp_path / "shards" / f"scaling-{shard}"
        directory.mkdir(parents=True)
        result = {"checker": "c", "fixed_models": 6, "rounds": rounds, "runs": [{"model": model}]}
        (directory / "c.json").write_text(json.dumps(result))
    timing.merge_scaling(tmp_path / "shards", tmp_path / "out")
    merged = json.loads((tmp_path / "out" / "c.json").read_text())
    assert merged["rounds"] == 2 and [r["model"] for r in merged["runs"]] == ["a", "b"]


def test_untimed_names_the_checkers_that_solve_too_few_but_some(tmp_path):
    (tmp_path / "examples").mkdir()
    for id, solved in (("manyan", 10), ("tlac", 8), ("apalache", 0)):
        runs = [{"model": str(i), "outcome": "agree" if i < solved else "unsupported"} for i in range(10)]
        data = {"runs": runs, "expected": {str(i): ["pass"] for i in range(10)}}
        (tmp_path / "examples" / f"{id}.json").write_text(json.dumps(data))
    assert timing.untimed(tmp_path, load()) == ["tlac"]
    assert timing.solves(tmp_path)["tlac"] == {str(i) for i in range(8)}
