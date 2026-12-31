import stat

from arena import kinds


def test_without_apalache_drops_only_those_modules():
    module = "EXTENDS Integers, TLC, Apalache, Variants\nVARIABLE x\n"
    assert kinds.without_apalache(module) == "EXTENDS Integers, TLC\nVARIABLE x\n"


def test_exit_statuses_keep_only_reruns_that_give_the_recorded_verdict(tmp_path, monkeypatch):
    fuzztla = tmp_path / "bin" / "fuzztla"
    fuzztla.parent.mkdir()
    # `fuzztla print`: a directory per corpus file, named by its hash, whose module names the hash.
    fuzztla.write_text(
        "#!/bin/sh\n"
        'out=${3#--output-dir=}\nfor f in $(cat "${4#@}"); do h=$(basename "$f" .cbor); mkdir -p "$out/$h"\n'
        'echo "$h" > "$out/$h/FuzzInput.tla"; echo "SPECIFICATION Spec" > "$out/$h/run1.cfg"; done\n'
    )
    checker = tmp_path / "checker"
    checker.write_text('#!/bin/sh\ngrep -q CHECK_DEADLOCK "$2" || exit 9\ncase $(cat "$1") in b) exit 0;; *) exit 13;; esac\n')
    for script in (fuzztla, checker):
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("FUZZTLA", str(tmp_path))
    monkeypatch.setattr(kinds, "tlc_command", lambda _: ["sh", "-c", "exit 12"])

    def record(verdict):
        return (verdict, None, None, None, "dir")

    stages = {
        "a": {"tlc": record("violation"), "generic": record("violation")},
        "b": {"tlc": record("violation"), "generic": record("violation")},
        "c": {"tlc": record("pass"), "generic": record("pass")},
    }
    preset = {"executable": str(checker), "arguments": ["{module}", "{config}"], "config_lines": ["CHECK_DEADLOCK FALSE"]}
    assert kinds.exit_statuses(tmp_path, stages, preset, timeout=10, cpus=2) == ({"a": (12, 13, False, (), ())}, 1)
