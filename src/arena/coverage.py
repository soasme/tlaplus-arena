"""The feature coverage track: targeted tests for TLC's supported TLA+ fragment."""

from __future__ import annotations

import json
import os
import platform
import time
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

from . import examples
from .registry import RESULTS, ROOT, Checker, ci_run, tlc_revision

FEATURES_DIR = ROOT / "features"


@dataclass(frozen=True)
class Feature:
    id: str
    category: str
    name: str
    module: str
    config: str
    expected: str
    states: int | None = None
    status: int | None = None  # TLC's exit status, when it is not 0
    violates: tuple[str, ...] = ()  # the names TLC's violation line gives


def load_features(directory: Path = FEATURES_DIR) -> list[Feature]:
    tables: dict[str, dict] = tomllib.loads((directory / "manifest.toml").read_text())
    return [Feature(id=id, **table) for id, table in tables.items()]


def run(
    checker: Checker,
    tools: dict[str, str],
    libraries: list[Path],
    *,
    directory: Path = FEATURES_DIR,
    timeout: float = 60,
    memory_mb: float = 4096,
) -> Path:
    """Run every targeted feature test with the checker, reusing examples.check."""
    features = load_features(directory)
    runs = []
    for f in features:
        model = examples.Model(f.config, f.module, "00:00:01", f.expected, f.states, f.status, violates=tuple(f.violates))
        result = examples.check(checker, model, directory, libraries, tools, 1, timeout, memory_mb)
        runs.append({**asdict(result), "feature": f.id, "category": f.category, "name": f.name})
        print(f"[coverage] {f.id}: {result.outcome}", flush=True)
    path = RESULTS / "coverage" / f"{checker.id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "checker": checker.id,
                "revision": checker.revision(),
                "version": checker.version(),
                "tlc": tlc_revision(),
                "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
                "date": time.strftime("%Y-%m-%d"),
                "run": ci_run(),
                "features": [asdict(f) for f in features],
                "runs": runs,
            },
            indent=1,
        )
        + "\n"
    )
    return path
