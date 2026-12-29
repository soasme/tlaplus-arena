import json
from dataclasses import dataclass, replace
from pathlib import Path

from arena import plan
from arena.registry import load

CHECKERS = load()
FULL = plan.full_lists(CHECKERS)


@dataclass(frozen=True)
class Pins(plan.Pins):
    def tree(self, revision: str, *paths: str) -> str:
        return ""  # FuzzTLA's generator and presets are the same at every revision


PINS = Pins({id: f"{id}-1" for id in CHECKERS}, "tlc-1", "spec-1", [], {"tier": ["a"]}, "f1", Path())
BASELINE = {"revisions": PINS.revisions, "tiers": PINS.tiers}


def publish(results: Path) -> None:
    """Results of every checker at PINS, with no repeatability or corpus yet."""
    tracks = [(t, FULL[t]) for t in plan.MEASURE] + [("timing", FULL["measured"]), ("scaling", FULL["parallel"])]
    for track, ids in tracks:
        (results / track).mkdir(parents=True)
        for id in ids:
            data = {"revision": PINS.revisions[id], "tlc": PINS.tlc, "seed": 7, "fuzztla": "f1", "features": [], "runs": []}
            data |= {"examples": PINS.examples, "expected": {}}
            (results / track / f"{id}.json").write_text(json.dumps(data))
    for id in FULL["measured"]:
        (results / "timing-own" / id).mkdir(parents=True)
        own = {"revision": PINS.revisions[id], "tlc": PINS.tlc, "examples": PINS.examples}
        (results / "timing-own" / id / f"{id}.json").write_text(json.dumps(own))


def run(results: Path, pinned: Pins = PINS, **more) -> dict:
    publish(results)
    return plan.plan(CHECKERS, results, pinned=pinned, baseline=BASELINE, run_id=99, **{"weekly": True, **more})


def test_a_week_with_no_change_runs_nothing(tmp_path):
    got = run(tmp_path)
    assert not got["anything"] and not any(got[track] for track in plan.LISTS)


def test_a_new_revision_runs_that_checker_and_the_joint_timing(tmp_path):
    got = run(tmp_path, replace(PINS, revisions=PINS.revisions | {"manyan": "manyan-2"}))
    for track in (*plan.MEASURE, "repeatability", "corpus"):
        assert got[track] == ["manyan"], track
    assert got["timing"] and got["scaling"] and got["measured"] == FULL["measured"] and got["seed"] == 7


def test_new_specs_measure_every_checker_but_repeat_none(tmp_path):
    got = run(tmp_path, replace(PINS, examples="spec-2"))
    assert got["examples"] == FULL["examples"] and got["timing"]
    assert got["conformance"] == got["repeatability"] == got["corpus"] == []


def test_a_new_tlc_measures_every_checker_on_a_new_corpus(tmp_path):
    got = run(tmp_path, replace(PINS, tlc="tlc-2"))
    assert got["conformance"] == FULL["conformance"] and got["seed"] == 99


def test_a_manual_run_takes_every_checker_it_is_given(tmp_path):
    publish(tmp_path)
    got = plan.plan(CHECKERS, tmp_path, run_id=99)
    assert all(got[track] == FULL[track] for track in plan.LISTS) and got["timing"] and got["seed"] == 99
    some = plan.plan(CHECKERS, tmp_path, only=["manyan"], tracks="measure", run_id=99)
    assert some["examples"] == ["manyan"] and some["repeatability"] == [] and not some["timing"] and some["seed"] == 7
