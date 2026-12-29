"""Which checkers each track of a workflow run takes.

A manual run takes every checker it is given. The weekly run, and a run of
`tracks=changed`, take those whose published results are behind the pins: the
checker's revision, TLC, the specs, or what FuzzTLA generates them with.
Repeatability and the corpus have no published result for most checkers, so
they compare with weekly-baseline.toml until they have one.
"""

from __future__ import annotations

import json
import subprocess
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

from . import corpus, coverage, timing
from .registry import ROOT, Checker

BASELINE = ROOT / "weekly-baseline.toml"
MEASURE = ("conformance", "gbt", "mt", "coverage", "examples", "multiworker")
LISTS = (*MEASURE, "repeatability", "corpus", "own")
# What FuzzTLA generates and judges a corpus with.
GENERATOR = ("src", "pom.xml", "libraries")


@dataclass(frozen=True)
class Pins:
    """What a run would measure now."""

    revisions: dict[str, str]
    tlc: str
    examples: str
    features: list[dict]
    tiers: dict[str, list[str]]  # each corpus tier's sources' commits
    fuzztla: str
    repo: Path  # a FuzzTLA clone holding its history

    def tree(self, revision: str, *paths: str) -> str:
        command = ["git", "-C", str(self.repo), "ls-tree", revision, "--", *paths]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def pins(checkers: dict[str, Checker], repo: Path, root: Path = ROOT) -> Pins:
    def variable(name: str) -> str:
        lines = (root / "Makefile").read_text().splitlines()
        return next(line.split("=", 1)[1].strip() for line in lines if line.startswith(f"{name} ="))

    command = ["git", "-C", str(root), "ls-tree", "HEAD", "fuzztla"]
    fuzztla = subprocess.run(command, check=True, capture_output=True, text=True).stdout.split()[2]
    tiers = {
        path.stem: [source.commit for source in corpus.load(path)]
        for path in sorted((root / "corpora").glob("*.toml"))
        if path.name != corpus.EXAMPLES.name
    }
    found = Pins(
        {},
        variable("TLC_REV"),
        corpus.load(corpus.EXAMPLES)[0].commit[:12],
        [asdict(f) for f in coverage.load_features()],
        tiers,
        fuzztla,
        repo,
    )
    for id, c in checkers.items():
        if id == "tlc":
            found.revisions[id] = found.tlc
        elif c.commit:
            found.revisions[id] = c.commit[:12]
        elif c.preset and (gitlink := found.tree(fuzztla, f"checkers/{id}").split()):
            found.revisions[id] = gitlink[2][:12]
    return found


def full_lists(checkers: dict[str, Checker]) -> dict[str, list[str]]:
    """Every checker each track can take."""
    measured = [id for id, c in checkers.items() if c.run]
    fuzzed = [id for id in measured if checkers[id].preset]  # FuzzTLA runs a checker by its preset
    judged = [id for id in measured if id in fuzzed or id == "tlc"]
    parallel = [id for id in measured if any("{workers}" in a for a in checkers[id].run)]
    return {
        "measured": measured,
        "parallel": parallel,
        "conformance": fuzzed,
        "gbt": [id for id in judged if not checkers[id].nonzero],
        "mt": judged,
        "coverage": measured,
        "examples": measured,
        "multiworker": parallel,
        "repeatability": parallel,
        "corpus": measured,
        "own": measured,
    }


def read(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def differs(result: dict | None, **pinned: object) -> bool:
    """Whether a result is missing or was taken at other pins. A field it lacks is not compared."""
    return result is None or any(result.get(key, value) != value for key, value in pinned.items())


def stale(checkers: dict[str, Checker], results: Path, pinned: Pins, baseline: dict) -> tuple[dict[str, list[str]], bool, bool]:
    """The checkers each track takes in a run of what changed, and whether to time and to scale."""
    full = full_lists(checkers)

    def at(id: str, **more: object) -> dict:
        return {"revision": pinned.revisions.get(id), "tlc": pinned.tlc, **more}

    def fuzz_stale(track: str, id: str) -> bool:
        d = read(results / track / f"{id}.json")
        if d is None or differs(d, **at(id)):
            return True
        old = d.get("fuzztla", pinned.fuzztla)
        preset = checkers[id].preset
        return any(
            pinned.tree(old, *paths) != pinned.tree(pinned.fuzztla, *paths)
            for paths in (GENERATOR, (preset,) if preset else ())
            if paths
        )

    lists = {track: [id for id in full[track] if fuzz_stale(track, id)] for track in ("conformance", "gbt", "mt")}
    lists["coverage"] = [
        id for id in full["coverage"] if differs(read(results / "coverage" / f"{id}.json"), **at(id, features=pinned.features))
    ]
    for track in ("examples", "multiworker"):
        lists[track] = [
            id for id in full[track] if differs(read(results / track / f"{id}.json"), **at(id, examples=pinned.examples))
        ]

    def published_or_baseline(found: list[dict], id: str) -> str | None:
        return found[0]["revision"] if found else baseline["revisions"].get(id)

    lists["repeatability"] = []
    for id in full["repeatability"]:
        found = [json.loads(p.read_text()) for p in sorted((results / "repeatability" / id).glob("*.json"))]
        if (was := published_or_baseline(found, id)) and was != pinned.revisions.get(id):
            lists["repeatability"].append(id)

    def corpus_stale(id: str) -> bool:
        for tier, commits in pinned.tiers.items():
            d = read(results / "corpus" / tier / f"{id}.json")
            was = published_or_baseline([d] if d else [], id)
            if was is None:
                if tier in baseline["tiers"]:
                    continue  # a checker with no first run yet: that one is dispatched by hand
                return True
            sources = [s["commit"] for s in d["sources"]] if d else baseline["tiers"].get(tier)
            if was != pinned.revisions.get(id) or sources != commits:
                return True
        return False

    lists["corpus"] = [id for id in full["corpus"] if corpus_stale(id)]

    def timed_stale(track: str) -> bool:
        files = [(p.stem, read(p)) for p in sorted((results / track).glob("*.json"))]
        return any(id in checkers and differs(d, **at(id, examples=pinned.examples)) for id, d in files)

    timed = timed_stale("timing") or bool(lists["examples"])
    scaled = timed_stale("scaling") or bool(set(lists["examples"]) & set(full["parallel"]))
    beside = set(lists["examples"]) | set(timing.untimed(results, checkers) if (results / "examples").is_dir() else [])
    lists["own"] = [
        id
        for id in full["own"]
        if id in beside and differs(read(results / "timing-own" / id / f"{id}.json"), **at(id, examples=pinned.examples))
    ]
    return lists, timed, scaled


def plan(
    checkers: dict[str, Checker],
    results: Path,
    *,
    repo: Path | None = None,
    only: list[str] | None = None,
    tracks: str = "",
    weekly: bool = False,
    seed: int | None = None,
    run_id: int = 0,
    pinned: Pins | None = None,
    baseline: dict | None = None,
) -> dict[str, object]:
    """The workflow's outputs: each track's checkers, whether to time them, and the corpus seed."""
    full = full_lists(checkers)
    changed = weekly or tracks == "changed"

    def wanted(token: str) -> bool:
        return changed or not tracks or token in tracks

    if changed:
        if pinned is None:
            if repo is None:
                raise ValueError("a run of what changed needs a FuzzTLA clone")
            pinned = pins(checkers, repo)
        lists, timed, scaled = stale(checkers, results, pinned, baseline or tomllib.loads(BASELINE.read_text()))
    else:
        lists, timed, scaled = {track: full[track] for track in LISTS}, True, True
    tokens = {**dict.fromkeys(MEASURE, "measure"), "repeatability": "repeatability", "corpus": "corpus", "own": "own"}
    for track in LISTS:
        lists[track] = [id for id in lists[track] if wanted(tokens[track]) and (not only or id in only)]
    # The timed tracks are one set of checkers' runs: a run of only some checkers has none.
    timed = timed and wanted("timing") and not only
    scaled = scaled and wanted("scaling") and not only and bool(full["parallel"])
    if only:
        lists["own"] = []

    partial = bool(only) or (changed and lists["conformance"] != full["conformance"])
    if seed is None:
        published = sorted((results / "conformance").glob("*.json"))
        seed = json.loads(published[0].read_text())["seed"] if partial and published else run_id
    return {
        **lists,
        "measured": [id for id in full["measured"] if not only or id in only],
        "parallel": [id for id in full["parallel"] if not only or id in only],
        "timing": timed,
        "scaling": scaled,
        "corpus_timing": bool(lists["corpus"]) and not only,
        "anything": timed or scaled or any(lists.values()),
        "seed": seed,
    }
