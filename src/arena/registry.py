"""The checkers of checkers.toml, and where their tools live."""

from __future__ import annotations

import os
import tomllib
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


def ci_run() -> str:
    """The GitHub Actions run this process is part of, or "" outside CI."""
    if "GITHUB_RUN_ID" not in os.environ:
        return ""
    return f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"


def fuzztla() -> Path:
    """The FuzzTLA checkout the checkers are built in: $FUZZTLA, or the fuzztla submodule's pin."""
    return Path(os.environ.get("FUZZTLA", ROOT / ".obj" / "model-checker-hardening")).resolve()


def tlc_revision() -> str:
    """The TLC commit FuzzTLA's tla2tools jar is built from, as its manifest says."""
    with zipfile.ZipFile(fuzztla() / "target" / "tla2tools.jar") as jar:
        manifest = jar.read("META-INF/MANIFEST.MF").decode()
    return next(line.split(":", 1)[1].strip() for line in manifest.splitlines() if line.startswith("X-Git-ShortRevision:"))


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
    # The open issue saying its results vary between runs of the same inputs.
    unstable: str = ""

    @property
    def nonzero(self) -> bool:
        return self.errors == "nonzero"

    def executable(self) -> Path | None:
        """The executable the preset names, built by `make <build>` in FuzzTLA."""
        if not self.preset:
            return None
        path = fuzztla() / self.preset
        exe = tomllib.loads(path.read_text())["generic"]["executable"]
        return (path.parent / exe).resolve()

    def revision(self) -> str:
        """The pinned revision: from FuzzTLA's VERSION file beside the executable, or its old -<rev> suffix."""
        exe = self.executable()
        if exe is None:
            return tlc_revision() if self.id == "tlc" else ""
        version = exe.parent / "VERSION"
        if version.exists():
            for line in version.read_text().splitlines():
                if line.startswith("commit "):
                    return line.split(None, 1)[1].strip()[:12]
        name = exe.parent.name if exe.parent != fuzztla() / "target" / "checkers" else exe.name
        return name.rsplit("-", 1)[-1]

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
