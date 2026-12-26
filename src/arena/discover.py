"""Propose sources for the corpus: public repositories in TLA⁺ with a license and .cfg files.

`python -m arena.discover` asks GitHub, through the `gh` command, for the most
starred repositories of the TLA language and lists those no manifest has yet.
It only proposes. Adding a tier takes a TLC run of each of its models.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Callable
from pathlib import Path

from . import corpus


def gh(path: str) -> dict:
    return json.loads(subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True).stdout)


def listed(directory: Path) -> set[str]:
    """The repositories the manifests already have, as owner/name in lower case."""
    return {s.repo.removeprefix("https://github.com/").lower() for tier in directory.glob("*.toml") for s in corpus.load(tier)}


def candidates(api: Callable[[str], dict], known: set[str], limit: int) -> list[dict]:
    """The repositories worth a look, of the `limit` most starred: with a license and at least one .cfg beside a .tla."""
    found = []
    for repo in api(f"search/repositories?q=language:TLA&sort=stars&per_page={limit}")["items"]:
        name, license = repo["full_name"], (repo["license"] or {}).get("spdx_id")
        # GitHub says NOASSERTION where there is a license file it cannot name: someone has to read it.
        if name.lower() in known or not license:
            continue
        paths = {entry["path"] for entry in api(f"repos/{name}/git/trees/{repo['default_branch']}?recursive=1")["tree"]}
        models = sum(path.endswith(".cfg") and f"{path.removesuffix('.cfg')}.tla" in paths for path in paths)
        if models:
            found.append(
                {
                    "repo": name,
                    "license": license,
                    "stars": repo["stargazers_count"],
                    "pushed": repo["pushed_at"][:10],
                    "models": models,
                }
            )
    return found


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m arena.discover", description=__doc__)
    parser.add_argument("--limit", type=int, default=50, help="repositories to look at, at most 100")
    arguments = parser.parse_args()
    print("| Repository | License | Stars | Last push | Models |\n|---|---|---|---|---|")
    for c in candidates(gh, listed(corpus.EXAMPLES.parent), arguments.limit):
        print(f"| https://github.com/{c['repo']} | {c['license']} | {c['stars']} | {c['pushed']} | {c['models']} |")


if __name__ == "__main__":
    main()
