import hashlib
import io

import pytest

from arena import bump as bump_module
from arena.bump import bump
from arena.registry import ROOT, load

RELEASE = "https://github.com/soasme/manyan/releases/download/v0.40.0"
FAKE = {
    "tag_name": "v0.40.0",
    "assets": [
        {"name": name, "browser_download_url": f"{RELEASE}/{name}"}
        for name in (
            "manyan-0.40.0-linux-arm64.tar.gz",
            "manyan-sem-0.40.0-linux-x86_64.tar.gz",
            "manyan-0.40.0-linux-x86_64.tar.gz",
            "SHA256SUMS",
        )
    ],
}


def test_bump_moves_only_the_checkers_url_sha256_and_commit():
    old = load()["manyan"]
    text = (
        "before = 1\n\n[manyan]\n"
        f'url = "{old.url}"\nsha256 = "{old.sha256}"\ncommit = "{old.commit}"\nexe = "manyan"\n\n[next]\nurl = "{old.url}"\n'
    )
    moved = bump(text, old, FAKE, "c" * 40, lambda url: f"digest of {url}")
    assert f'url = "{RELEASE}/manyan-0.40.0-linux-x86_64.tar.gz"' in moved
    assert f'sha256 = "digest of {RELEASE}/manyan-0.40.0-linux-x86_64.tar.gz"' in moved
    assert f'commit = "{"c" * 40}"' in moved
    assert moved.endswith(f'[next]\nurl = "{old.url}"\n')  # the next table keeps its pin
    assert moved.startswith("before = 1\n\n[manyan]\n") and 'exe = "manyan"' in moved


def test_bump_refuses_a_release_of_another_repository():
    apalache = load()["apalache"]
    with pytest.raises(ValueError, match="not pinned to a release of"):
        bump("", apalache, FAKE, "c" * 40)


def test_latest_moves_every_checker_pinned_to_the_same_release(tmp_path, monkeypatch):
    checkers = load()
    path = tmp_path / "checkers.toml"
    path.write_text((ROOT / "checkers.toml").read_text())
    monkeypatch.setattr(bump_module, "gh", lambda api: FAKE if api.endswith("latest") else {"sha": "c" * 40})
    monkeypatch.setattr(bump_module.urllib.request, "urlopen", lambda url: io.BytesIO(b"archive"))
    assert bump_module.latest(checkers["manyan"], checkers, path) == "v0.40.0"
    moved = load(path)
    assert moved["manyan"].url == moved["manyan-jit"].url == f"{RELEASE}/manyan-0.40.0-linux-x86_64.tar.gz"
    assert moved["manyan"].sha256 == moved["manyan-jit"].sha256 == hashlib.sha256(b"archive").hexdigest()
    assert moved["apalache"] == checkers["apalache"]
