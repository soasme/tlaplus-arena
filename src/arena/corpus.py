"""The corpus: public specs pinned at commits, one manifest per tier in corpora/.

A manifest lists its sources, each a repository at a full commit with its
license, the models to check with the result TLC gives each, and the models
left out with why. The arena keeps no spec text.

`python -m arena.corpus CHECKOUT` prints the models of a tlaplus/Examples
checkout, to write corpora/examples.toml again when its pin moves.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .outcome import verdict_of_status
from .registry import ROOT

EXAMPLES = ROOT / "corpora" / "examples.toml"
# The results tlaplus/Examples records that the arena checks, each with the exit status TLC gives it.
RECORDED = {"success": 0, "safety failure": 12, "liveness failure": 13}


@dataclass(frozen=True)
class Model:
    path: str  # the .cfg, from the repository's root
    module: str  # the .tla
    runtime: str  # hh:mm:ss, as its source records it
    expected: str
    states: int | None
    status: int | None = None  # the exit status of the expected result
    timeout: float | None = None  # seconds each check of it may take, where its tier sets one
    note: str = ""  # what a reader should know about the expected result
    violates: tuple[str, ...] = ()  # the names TLC's violation line gives


@dataclass(frozen=True)
class Source:
    repo: str
    commit: str
    license: str
    models: tuple[Model, ...]
    excluded: dict[str, str]  # .cfg to why it is left out for every checker


def load(path: Path) -> list[Source]:
    sources = []
    for source in tomllib.loads(path.read_text())["source"]:
        models = tuple(
            Model(
                m["config"],
                m["module"],
                m["runtime"],
                verdict_of_status(m["status"]),
                m.get("states"),
                m["status"],
                m.get("timeout"),
                m.get("note", ""),
                tuple(m.get("violates", ())),
            )
            for m in source["models"]
        )
        excluded = {x["config"]: x["reason"] for x in source.get("excluded", [])}
        sources.append(Source(source["repo"], source["commit"], source["license"], models, excluded))
    return sources


def git(directory: Path, *arguments: str, waits: tuple[int, ...] = ()) -> None:
    """Run git in `directory`, again after each of `waits` seconds while it fails."""
    command = ["git", "-C", str(directory), *arguments]
    for wait in waits:
        if subprocess.run(command).returncode == 0:
            return
        time.sleep(wait)
    subprocess.run(command, check=True)


def fetch(source: Source, directory: Path) -> Path:
    """The source's checkout under `directory`, fetching its pinned commit alone when not there."""
    checkout = directory / f"{'-'.join(source.repo.rstrip('/').split('/')[-2:])}-{source.commit}"
    if not checkout.exists():
        partial = checkout.with_name(checkout.name + ".tmp")
        shutil.rmtree(partial, ignore_errors=True)
        partial.mkdir(parents=True)
        git(partial, "init", "-q")
        # GitHub now and then answers 403 to a fetch it serves a minute later.
        git(partial, "fetch", "-q", "--depth", "1", source.repo, source.commit, waits=(30, 120))
        git(partial, "checkout", "-q", "FETCH_HEAD")
        partial.rename(checkout)
    return checkout


def from_examples(checkout: Path, excluded: dict[str, str]) -> list[str]:
    """The manifest's line for each exhaustive-search model whose result and runtime Examples records."""
    lines = []
    for manifest in sorted(checkout.glob("specifications/*/manifest.json")):
        for module in json.loads(manifest.read_text())["modules"]:
            for model in module["models"]:
                if (
                    model["mode"] == "exhaustive search"
                    and model["result"] in RECORDED
                    and model["runtime"] != "unknown"
                    and "action composition" not in module["features"]
                    and model["path"] not in excluded
                ):
                    # A JSON string is a TOML string.
                    fields = [("config", model["path"]), ("module", module["path"]), ("runtime", model["runtime"])]
                    fields += [("status", RECORDED[model["result"]])]
                    fields += [("states", model["distinctStates"])] if model.get("distinctStates") is not None else []
                    lines.append("  { " + ", ".join(f"{k} = {json.dumps(v)}" for k, v in fields) + " },")
    return lines


if __name__ == "__main__":
    print(*from_examples(Path(sys.argv[1]), load(EXAMPLES)[0].excluded), sep="\n")
