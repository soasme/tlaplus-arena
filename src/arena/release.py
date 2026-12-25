"""Checkers downloaded from a tlaplus-mc-standalone release, staged where FuzzTLA stages its builds."""

from __future__ import annotations

import hashlib
import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path

REPO = "https://github.com/soasme/tlaplus-mc-standalone/releases/download"


def download(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        raise SystemExit(f"{url}: SHA-256 is {digest}, not the pinned {sha256}")
    return data


def stage(checker: str, release: str, sums_sha256: str, checkers: Path, *, base: str = REPO) -> Path:
    """Put CHECKER's linux-x86_64 binary and VERSION in checkers/CHECKER/, and return the binary.

    The pin is the release's name and the SHA-256 of its SHA256SUMS, which lists every archive's.
    """
    url = f"{base}/{release}"
    sums = download(f"{url}/SHA256SUMS", sums_sha256).decode()
    digests = {name: digest for digest, name in (line.split() for line in sums.splitlines())}
    # A version starts with a digit, which keeps tlc apart from tlc-rs and tlc-static.
    names = [n for n in digests if re.fullmatch(rf"{re.escape(checker)}-\d.*-linux-x86_64\.tar\.gz", n)]
    if len(names) != 1:
        raise SystemExit(f"release {release} has no linux-x86_64 archive of {checker}")
    with tarfile.open(fileobj=io.BytesIO(download(f"{url}/{names[0]}", digests[names[0]]))) as archive:

        def read(path: str) -> bytes:
            member = archive.extractfile(f"{checker}/{path}")
            assert member is not None, path
            return member.read()

        info = json.loads(read("checker.json"))
        binary = read(f"bin/{checker}")
    directory = checkers / checker
    directory.mkdir(parents=True, exist_ok=True)
    executable = directory / checker
    executable.write_bytes(binary)
    executable.chmod(0o755)
    (directory / "VERSION").write_text(f"release {release} {info['version']}\ncommit {info['commit']}\n")
    return executable
