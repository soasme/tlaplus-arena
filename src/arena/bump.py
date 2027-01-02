"""Move a checker pinned to a release of its own repository to that repository's latest release."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import urllib.request
from collections.abc import Callable
from pathlib import Path

from .registry import RELEASE_TAG, ROOT, Checker

VERSION = r"\d+(?:\.\d+)+"


def gh(path: str) -> dict:
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True).stdout)


def sha256(url: str) -> str:
    with urllib.request.urlopen(url) as response:
        return hashlib.file_digest(response, "sha256").hexdigest()


def bump(text: str, c: Checker, release: dict, commit: str, digest: Callable[[str], str] = sha256) -> str:
    """`text` with c's url, sha256 and commit moved to `release`, whose tag was built from `commit`."""
    pinned = RELEASE_TAG.match(c.url)
    if not pinned or f"https://github.com/{pinned[1]}" != c.repo:
        raise ValueError(f"{c.id} is not pinned to a release of {c.repo}, so its commit is not the release's")
    name = c.url.rsplit("/", 1)[-1]
    asset = re.compile(VERSION.join(map(re.escape, re.split(VERSION, name))))
    (url,) = [a["browser_download_url"] for a in release["assets"] if asset.fullmatch(a["name"])]
    table = re.search(rf"^\[{re.escape(c.id)}\]\n.*?(?=^\[|\Z)", text, re.M | re.S)
    assert table
    moved = table[0]
    for key, old, new in (("url", c.url, url), ("sha256", c.sha256, digest(url)), ("commit", c.commit, commit)):
        moved = moved.replace(f'{key} = "{old}"', f'{key} = "{new}"')
    return text.replace(table[0], moved)


def latest(c: Checker, checkers: dict[str, Checker], path: Path = ROOT / "checkers.toml") -> str:
    """Pin c, and every checker pinned to the same release, in checkers.toml to its repository's latest release, and name it."""
    repo = c.repo.removeprefix("https://github.com/")
    release = gh(f"repos/{repo}/releases/latest")
    commit = gh(f"repos/{repo}/commits/{release['tag_name']}")["sha"]
    text = path.read_text()
    for twin in (t for t in checkers.values() if t.url == c.url):
        text = bump(text, twin, release, commit)
    path.write_text(text)
    return release["tag_name"]
