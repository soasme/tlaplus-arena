import json

from arena import compare, registry
from arena.registry import load


def test_the_build_runs_with_and_without_comp_beside_ttla(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "RELEASES", tmp_path / "releases")
    binary = tmp_path / "manyan"
    binary.write_text("#!/bin/sh\n")
    found = compare.contenders(load(), binary, "a" * 40)
    assert [c.id for c in found] == ["manyan-comp", "manyan-build", "ttla"]
    comp, plain, _ = found
    assert "-comp" in comp.run and comp.run == (plain.run[0], "-comp", *plain.run[1:])
    assert comp.executable() == tmp_path / "releases" / "manyan-comp" / "manyan"
    assert comp.revision() == "a" * 12


def test_summary_sums_only_models_every_checker_solves(tmp_path):
    def runs(cpu, outcome="agree"):
        return [
            {"model": m, "round": r, "cpu_seconds": cpu, "outcome": outcome if m == "B" else "agree"}
            for m in ("A", "B")
            for r in range(3)
        ]

    (tmp_path / "timing").mkdir()
    for id, data in (("manyan-comp", runs(1.0, "crash")), ("manyan-build", runs(4.0)), ("ttla", runs(2.0))):
        (tmp_path / "timing" / f"{id}.json").write_text(json.dumps({"runs": data}))
    compare.summarize(tmp_path, ["manyan-comp", "manyan-build", "ttla"])
    summary = (tmp_path / "summary.md").read_text()
    assert "over the 1 models" in summary and "| manyan-build | 4.00 | 2.00 |" in summary and "- manyan-comp: B: crash" in summary
    assert (tmp_path / "cpu.csv").read_text().splitlines()[1] == "A,1.0,4.0,2.0"
