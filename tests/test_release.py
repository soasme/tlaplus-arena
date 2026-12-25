import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from arena import release


def archive(path: Path, checker: str) -> str:
    files = {"checker.json": json.dumps({"version": "1.2.3", "commit": "a" * 40}), f"bin/{checker}": "#!/bin/sh\n"}
    with tarfile.open(path, "w:gz") as tar:
        for name, text in files.items():
            member = tarfile.TarInfo(f"{checker}/{name}")
            member.size = len(text)
            tar.addfile(member, io.BytesIO(text.encode()))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def published(tmp_path: Path) -> str:
    directory = tmp_path / "20261224"
    directory.mkdir()
    names = ["tlc-1.8.0-linux-x86_64.tar.gz", "tlc-rs-0.5.0-linux-x86_64.tar.gz"]
    digests = [archive(directory / name, checker) for name, checker in zip(names, ("tlc", "tlc-rs"), strict=True)]
    sums = "".join(f"{d}  {n}\n" for d, n in zip(digests, names, strict=True))
    (directory / "SHA256SUMS").write_text(sums)
    return hashlib.sha256(sums.encode()).hexdigest()


def test_stage(tmp_path: Path) -> None:
    pin = published(tmp_path)
    exe = release.stage("tlc", "20261224", pin, tmp_path / "out", base=tmp_path.as_uri())
    assert exe == tmp_path / "out" / "tlc" / "tlc"
    assert exe.stat().st_mode & 0o111
    assert (exe.parent / "VERSION").read_text() == f"release 20261224 1.2.3\ncommit {'a' * 40}\n"


def test_changed_release(tmp_path: Path) -> None:
    published(tmp_path)
    with pytest.raises(SystemExit, match="not the pinned"):
        release.stage("tlc", "20261224", "0" * 64, tmp_path / "out", base=tmp_path.as_uri())
