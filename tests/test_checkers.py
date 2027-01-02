from dataclasses import replace

from arena.fuzz import preset
from arena.registry import Checker, load


def test_manyan_jit_is_the_same_release_as_manyan_run_with_jit():
    checkers = load()
    manyan, jit = checkers["manyan"], checkers["manyan-jit"]
    for key in ("repo", "url", "sha256", "commit", "exe", "preset"):
        assert getattr(jit, key) == getattr(manyan, key), key
    assert jit.run == (manyan.run[0], "-jit", *manyan.run[1:])
    assert jit.flags == ("-jit",)


def test_a_flag_of_the_checker_leads_the_presets_arguments(tmp_path, monkeypatch):
    (tmp_path / "generic").mkdir()
    (tmp_path / "generic" / "tool.toml").write_text('[generic]\nexecutable = "tool"\narguments = ["-config", "{config}"]\n')
    monkeypatch.setenv("FUZZTLA", str(tmp_path))
    checker = Checker(id="tool", name="Tool", repo="", language="", preset="generic/tool.toml", flags=("-jit",))
    assert '["-jit", "-config", "{config}"]' in preset(checker, tmp_path).read_text()
    assert '["-config", "{config}"]' in preset(replace(checker, flags=()), tmp_path).read_text()
