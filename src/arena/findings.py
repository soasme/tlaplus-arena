"""The findings track: the defects FuzzTLA filed, per checker.

Each file of FuzzTLA's findings/ is one confirmed defect, with its state
(open or closed) and the labels of the tools it is in.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .registry import RESULTS, fuzztla, load

FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def parse(path: Path) -> dict:
    text = path.read_text()
    front, title = FRONT.match(text), re.search(r"^# (.+)$", text, re.M)
    if not (front and title):
        raise ValueError(f"{path} has no front matter or no title")
    front = dict(line.split(":", 1) for line in front.group(1).splitlines())
    return {
        "id": path.stem,
        "path": path.relative_to(path.parents[2]).as_posix(),
        "state": front["state"].strip(),
        "labels": [label.strip() for label in front["labels"].strip(" []").split(",")],
        "title": title.group(1),
    }


def all_findings() -> list[dict]:
    return [parse(p) for p in sorted(fuzztla().glob("findings/*/*.md")) if p.name != "README.md"]


def run() -> Path:
    root = fuzztla()
    commit = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--short=12", "HEAD"], text=True, stdout=subprocess.PIPE, check=True
    ).stdout.strip()
    listed = {label for checker in load().values() for label in checker.findings}
    path = RESULTS / "findings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "fuzztla": commit,
                "findings": [f for f in all_findings() if listed & set(f["labels"])],
            },
            indent=1,
        )
        + "\n"
    )
    return path
