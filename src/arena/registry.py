"""The checkers of checkers.toml, and where their tools live."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tarfile
import time
import tomllib
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
RELEASES = ROOT / ".obj" / "releases"  # where the checkers that come as release archives unpack


def ci_run() -> str:
    """The GitHub Actions run this process is part of, or "" outside CI."""
    if "GITHUB_RUN_ID" not in os.environ:
        return ""
    return f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"


def fuzztla() -> Path:
    """The FuzzTLA checkout the checkers are built in: $FUZZTLA, or the fuzztla submodule's pin."""
    return Path(os.environ.get("FUZZTLA", ROOT / ".obj" / "fuzztla")).resolve()


def tlc_revision() -> str:
    """The TLC commit FuzzTLA's tla2tools jar is built from, as its manifest says."""
    with zipfile.ZipFile(fuzztla() / "target" / "tla2tools.jar") as jar:
        manifest = jar.read("META-INF/MANIFEST.MF").decode()
    return next(line.split(":", 1)[1].strip() for line in manifest.splitlines() if line.startswith("X-Git-ShortRevision:"))


RELEASE_TAG = re.compile(r"^https://github\.com/([^/]+/[^/]+)/releases/download/([^/]+)/")


@dataclass(frozen=True)
class Checker:
    id: str
    name: str
    repo: str
    language: str
    build: str = ""
    preset: str = ""
    run: tuple[str, ...] = ()
    errors: str = "exact"
    findings: tuple[str, ...] = field(default_factory=tuple)
    # Arguments the conformance track puts before those of the preset's command.
    flags: tuple[str, ...] = ()
    # A release archive holding the checker, in place of a build by FuzzTLA: its address and
    # digest, the commit it was built from, and the executable's path below its top directory.
    url: str = ""
    sha256: str = ""
    commit: str = ""
    exe: str = ""
    # The open issue saying its results vary between runs of the same inputs.
    unstable: str = ""
    # Why it solves none of the real specs, for the Report page.
    unsolved: str = ""
    note: str = ""

    @property
    def nonzero(self) -> bool:
        return self.errors == "nonzero"

    def executable(self) -> Path | None:
        """The executable the preset names, built by `make <build>` in FuzzTLA or fetched there;
        without a preset, the one of the release archive."""
        if not self.preset:
            return RELEASES / self.id / self.exe if self.url else None
        path = fuzztla() / self.preset
        exe = tomllib.loads(path.read_text())["generic"]["executable"]
        return (path.parent / exe).resolve()

    def revision(self) -> str:
        """The pinned revision: from FuzzTLA's VERSION file beside the executable, or its old -<rev> suffix."""
        exe = self.executable()
        if exe is None:
            return tlc_revision() if self.id == "tlc" else ""
        if self.commit and not self.preset:
            return self.commit[:12]
        version = exe.parent / "VERSION"
        if version.exists():
            for line in version.read_text().splitlines():
                if line.startswith("commit "):
                    return line.split(None, 1)[1].strip()[:12]
        name = exe.parent.name if exe.parent != fuzztla() / "target" / "checkers" else exe.name
        return name.rsplit("-", 1)[-1]

    def release_version(self, revision: str) -> str:
        """The release's tag, only if `revision` is the pinned commit: an older result keeps no tag of its own."""
        return self.version() if len(revision) >= 7 and self.commit.startswith(revision) else ""

    def version(self) -> str:
        """The version in the archive name, else the release tag, without a leading v; or the tag FuzzTLA recorded at build time, if known."""
        if self.url:
            archive = re.fullmatch(rf"{re.escape(self.id)}-(.+)-linux-x86_64\.tar\.gz", self.url.rsplit("/", 1)[-1])
            tag = m[2] if (m := RELEASE_TAG.match(self.url)) else ""
            return (archive[1] if archive else tag).removeprefix("v")
        exe = self.executable()
        if exe is not None and (version := exe.parent / "VERSION").exists():
            for line in version.read_text().splitlines():
                if line.startswith("tag "):
                    return line.removeprefix("tag ").strip()
        return ""

    def fetch(self) -> None:
        """Unpack the release archive, and put its executable where a preset expects a build."""
        if not self.url:
            return
        RELEASES.mkdir(parents=True, exist_ok=True)
        archive = RELEASES / f"{self.sha256}.tar.gz"  # checkers pinned to one release share its download
        for attempt in range(0 if archive.exists() else 3):
            try:
                urllib.request.urlretrieve(self.url, archive)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(30 * (attempt + 1))
        with archive.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if digest != self.sha256:
            archive.unlink()
            raise ValueError(f"{self.url} has sha256 {digest}, not {self.sha256}")
        unpacked = RELEASES / f"{self.id}.tmp"
        shutil.rmtree(unpacked, ignore_errors=True)
        with tarfile.open(archive) as tar:
            tar.extractall(unpacked, filter="data")
        (top,) = unpacked.iterdir()
        directory = RELEASES / self.id
        shutil.rmtree(directory, ignore_errors=True)
        top.rename(directory)
        unpacked.rmdir()
        if target := self.executable() if self.preset else None:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(directory / self.exe, target)
            tag = f"tag {version}\n" if (version := self.version()) else ""
            (target.parent / "VERSION").write_text(f"{tag}commit {self.commit}\n")

    def command(self, **values: str) -> list[str]:
        exe = self.executable()
        values = {"exe": str(exe) if exe else "", "fuzztla": str(fuzztla()), **values}
        return [arg.format(**values) for arg in self.run]


def load(path: Path = ROOT / "checkers.toml") -> dict[str, Checker]:
    tables: dict[str, dict] = tomllib.loads(path.read_text())
    return {
        id: Checker(id=id, **{k: tuple(v) if isinstance(v, list) else v for k, v in table.items()})  # type: ignore[arg-type]
        for id, table in tables.items()
    }
