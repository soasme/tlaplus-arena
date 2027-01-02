import hashlib
import shutil
import tarfile
from dataclasses import replace
from pathlib import Path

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
    checker = release(tmp_path)
    archive = tmp_path / "tool.tar.gz"
    monkeypatch.setattr(registry.urllib.request, "urlretrieve", lambda url, path: shutil.copy(archive, path))
    url = "https://github.com/o/tool/releases/download/v1.2.3/tool-linux-x86_64.tar.gz"
    checker = replace(checker, preset="generic/tool.toml", url=url)
    checker.fetch()
    assert checker.executable().read_text() == "binary"
    assert checker.revision() == "0123456789ab"
    assert (checker.executable().parent / "VERSION").read_text() == "tag 1.2.3\ncommit 0123456789abcdef\n"
    assert checker.version() == "1.2.3"


@pytest.mark.parametrize(
    "id, repo, tag, archive, version",
    [
        ("apalache", "soasme/tlaplus-mc-standalone", "20261227.1", "apalache-0.63.0-linux-x86_64.tar.gz", "0.63.0"),
        ("manyan", "soasme/manyan", "v0.40.2", "manyan-0.40.2-linux-x86_64.tar.gz", "0.40.2"),
        ("stla", "vjeux/stlaplus", "v1.34.0", "stla-linux-x86_64.tar.gz", "1.34.0"),
    ],
)
def test_the_version_is_in_the_archive_name_else_the_release_tag(id, repo, tag, archive, version):
    url = f"https://github.com/{repo}/releases/download/{tag}/{archive}"
    tool = registry.Checker(id=id, name=id, repo="", language="", url=url, commit="0123456789abcdef")
    assert tool.version() == version
    assert tool.release_version("0123456789ab") == version
    assert tool.release_version("fedcba987654") == ""  # a result of another pin keeps no version
    assert replace(tool, url="built here").version() == ""
    assert replace(tool, url="", commit="").release_version("0123456789ab") == ""


def test_fetch_refuses_another_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "RELEASES", tmp_path / "releases")
    with pytest.raises(ValueError, match="sha256"):
        replace(release(tmp_path), sha256="0" * 64).fetch()


def test_checkers_of_one_release_download_it_once(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "RELEASES", tmp_path / "releases")
    checker = release(tmp_path)
    twin = replace(checker, id="twin")
    checker.fetch()
    Path(checker.url.removeprefix("file://")).unlink()  # a second download would fail
    twin.fetch()
    assert twin.executable() == tmp_path / "releases/twin/bin/tool"
