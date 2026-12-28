import hashlib
import tarfile
from dataclasses import replace

import pytest

from arena import registry


def release(tmp_path):
    (tmp_path / "tool-1/bin").mkdir(parents=True)
    (tmp_path / "tool-1/bin/tool").write_text("binary")
    archive = tmp_path / "tool.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(tmp_path / "tool-1", "tool-1")
    return registry.Checker(
        id="tool",
        name="Tool",
        repo="",
        language="",
        url=archive.as_uri(),
        sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        commit="0123456789abcdef",
        exe="bin/tool",
    )


def test_fetch_unpacks_the_release_below_its_top_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "RELEASES", tmp_path / "releases")
    checker = release(tmp_path)
    checker.fetch()
    assert checker.executable() == tmp_path / "releases/tool/bin/tool"
    assert checker.executable().read_text() == "binary"
    assert checker.revision() == "0123456789ab"


def test_fetch_puts_the_executable_where_the_preset_expects_it(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "RELEASES", tmp_path / "releases")
    monkeypatch.setenv("FUZZTLA", str(tmp_path / "fuzztla"))
    (tmp_path / "fuzztla/generic").mkdir(parents=True)
    (tmp_path / "fuzztla/generic/tool.toml").write_text('[generic]\nexecutable = "../target/checkers/tool/tool"\n')
    checker = replace(release(tmp_path), preset="generic/tool.toml")
    checker.fetch()
    assert checker.executable().read_text() == "binary"
    assert checker.revision() == "0123456789ab"


def test_fetch_refuses_another_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "RELEASES", tmp_path / "releases")
    with pytest.raises(ValueError, match="sha256"):
        replace(release(tmp_path), sha256="0" * 64).fetch()
