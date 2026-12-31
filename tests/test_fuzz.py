import sqlite3

import pytest

from arena.fuzz import (
    clears,
    configure,
    corpus_id,
    corpus_profile,
    judgment,
    summarize,
    summarize_oracle,
    verdict,
)

CONFIG = """\
[seeds]
# a comment
generator = 1
tlc_fp = 2
tlc_seed = 3
[workflow]
max_entries = 1000
checkers = ["tlc"]
[workflow.inputs]
known_defects = ["../signatures/all-defects.toml"]
[workflow.parser]
timeout_sec = 30
[workflow.tlc]
timeout_sec = 30
max_heap_mb = 512
[workflow.generic]
timeout_sec = 30
max_heap_mb = 2048
workers = 4
[mutator]
enabled = true
feedback_ratio = 0.5
"""


def test_configure_sets_each_key_in_its_table(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(CONFIG)
    configure(path, entries=500, seed=262, timeout=60, cpus=2)
    text = path.read_text()
    assert "generator = 262\ntlc_fp = 0\ntlc_seed = 0" in text
    assert "max_entries = 500" in text and 'checkers = ["tlc", "generic"]' in text
    assert "known_defects = []" in text and "enabled = true\nfeedback_ratio = 0.0" in text
    assert "[workflow.parser]\ntimeout_sec = 30" in text  # untouched
    assert "[workflow.tlc]\ntimeout_sec = 60\nmax_heap_mb = 512" in text
    assert "[workflow.generic]\ntimeout_sec = 60\nmax_heap_mb = 0\nworkers = 2" in text


@pytest.mark.parametrize(
    ("stage", "code", "report", "expected"),
    [
        ("crashed", None, "Manyan timed out after PT1M", ("timeout", None)),
        ("crashed", None, "Manyan exited with status 139", ("crash", None)),
        ("crashed", None, "Manyan exited with status 255\nError: Head", ("error", 255)),
        ("crashed", None, "TLC error code 1000 mapped to exit status 255", ("error", 255)),
        ("crashed", None, "Manyan exited with status 255\njava.lang.StackOverflowError", ("crash", None)),
        ("crashed", None, "", ("crash", None)),
        ("fail", 150, "", ("unsupported", 150)),
        ("fail", 75, "", ("error", 75)),
        ("fail", 1, "", ("error", None)),
        ("counterexample", None, "", ("violation", None)),
    ],
)
def test_verdict(stage, code, report, expected):
    assert verdict(stage, code, report) == expected


def database(path, rows):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE entry (id INTEGER, directory TEXT, hash TEXT)")
    db.execute(
        "CREATE TABLE stage (entryId INTEGER, stage TEXT, verdict TEXT, code INTEGER, detail TEXT, distinctStates INTEGER)"
    )
    for id, (hash, directory, stage, *record) in enumerate(rows):
        db.execute("INSERT INTO entry VALUES (?, ?, ?)", (id, directory, hash))
        db.execute("INSERT INTO stage VALUES (?, ?, ?, ?, ?, ?)", (id, stage, *record))
    db.commit()
    db.close()


def test_summarize_joins_the_copies_of_an_entry(tmp_path):
    path = tmp_path / "corpus.sqlite"
    database(
        path,
        [
            ("a", "02tlc-pass", "tlc", "pass", None, None, 4),
            ("a", "02gen-pass", "generic", "pass", None, None, 4),
            ("b", "03aggregator-fail", "tlc", "counterexample", None, None, None),
            ("b", "03aggregator-fail", "generic", "pass", None, None, 9),
            ("c", "02tlc-crash", "tlc", "crashed", None, "TLC timed out", None),
            ("c", "02gen-pass", "generic", "pass", None, None, 1),
            ("d", "02gen-fail", "generic", "fail", 150, "unknown operator", None),
            ("d", "02tlc-pass", "tlc", "pass", None, None, 3),
            ("e", "02tlc-pass", "tlc", "pass", None, None, 2),
        ],
    )
    summary = summarize(path, nonzero=False, judge=lambda h: {"b": "TLC defect"}[h])
    assert {k: v for k, v in summary["counts"].items() if v} == {"agree": 1, "missed violation": 1, "unsupported": 1}
    assert summary["judgments"] == {"checker defect": 0, "TLC defect": 1, "documented difference": 0, "unresolved": 0}
    assert summary["excluded"] == {"TLC crashed or timed out": 1, "not checked by both": 1}
    assert summary["excluded_verdicts"] == {"crash": {"pass": 1}}
    disputed = summary["samples"]["missed violation"][0]
    assert (disputed["directory"], disputed["judgment"]) == ("03aggregator-fail", "TLC defect")
    unsupported = summary["samples"]["unsupported"][0]
    assert (unsupported["detail"], unsupported["status"]) == ("unknown operator", 150)


def test_judgment_follows_the_document_the_triager_names():
    findings = {"manyan-003.md": ["manyan"], "tlc-010.md": ["tlc"], "apalache-001.md": ["apalache"]}
    assert judgment("manyan-003.md", ("manyan",), findings) == "checker defect"
    assert judgment("tlc-010.md", ("manyan",), findings) == "TLC defect"
    assert judgment("lazy-function-constructor.md", ("manyan",), findings) == "documented difference"
    assert judgment("apalache-001.md", ("manyan",), findings) == "unresolved"
    assert judgment("NEW", ("manyan",), findings) == "unresolved"
    assert judgment("STATE_COUNT", ("manyan",), findings) == "unresolved"


def test_corpus_profile_counts_constructs_and_unsupported(tmp_path):
    path = tmp_path / "corpus.sqlite"
    database(
        path,
        [
            ("a", "02gen-pass", "generic", "pass", None, None, 4),
            ("b", "02gen-fail", "generic", "fail", 150, "parse error", None),
        ],
    )
    assert corpus_profile(path) == {}
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE expr (entryId INTEGER, name TEXT, occurrences INTEGER)")
        db.executemany("INSERT INTO expr VALUES (?, ?, ?)", [(0, "SetEnum", 2), (1, "SetEnum", 1), (1, "Choose", 1)])
    assert corpus_profile(path) == {"constructs": {"SetEnum": 2, "Choose": 1}, "unsupported": {"Choose": 1, "SetEnum": 1}}


def test_summarize_oracle_judges_gbt_and_mt(tmp_path):
    path = tmp_path / "gbt.sqlite"
    database(
        path,
        [
            ("a", "03aggregator-pass", "generic", "pass", None, None, 4),
            ("a", "03aggregator-pass", "aggregator", "pass", None, None, None),
            ("b", "03aggregator-fail", "generic", "pass", None, None, 4),
            ("b", "03aggregator-fail", "aggregator", "fail", None, None, None),
            ("c", "03aggregator-fail", "generic", "counterexample", None, None, None),
            ("c", "03aggregator-fail", "aggregator", "fail", None, None, None),
            ("d", "02gen-fail", "generic", "fail", 150, "parse error", None),
        ],
    )
    summary = summarize_oracle(path, stage="generic", nonzero=False)
    assert {k: v for k, v in summary["counts"].items() if v} == {
        "agree": 1,
        "missed violation": 1,
        "false violation": 1,
        "unsupported": 1,
    }


def test_summarize_oracle_compares_with_tlc_where_the_oracle_cannot(tmp_path):
    path = tmp_path / "gbt.sqlite"
    database(
        path,
        [
            ("a", "02tlc-crash", "tlc", "crashed", None, None, None),
            ("a", "02gen-crash", "generic", "crashed", None, None, None),
            ("b", "03aggregator-fail", "tlc", "pass", None, None, 4),
            ("b", "03aggregator-fail", "generic", "pass", None, None, 3),
            ("b", "03aggregator-fail", "aggregator", "fail", None, None, None),
            ("c", "02tlc-crash", "tlc", "crashed", None, None, None),
            ("c", "02gen-pass", "generic", "pass", None, None, 1),
            ("d", "02tlc-crash", "tlc", "crashed", None, None, None),
            ("d", "02gen-pass", "generic", "pass", None, None, 1),
        ],
    )
    for directory, hash, status in (("02tlc-crash", "a", 255), ("02gen-crash", "a", 255), ("02tlc-crash", "c", 255)):
        (tmp_path / directory).mkdir(exist_ok=True)
        (tmp_path / directory / f"{hash}.stacktrace").write_text(f"mapped to exit status {status}\n")
    (tmp_path / "02tlc-crash" / "d.stacktrace").write_text("TLC timed out\n")
    summary = summarize_oracle(path, stage="generic", nonzero=False)
    assert {k: v for k, v in summary["counts"].items() if v} == {"agree": 1, "error disputed": 1, "state count": 1}
    assert summary["excluded"]["TLC crashed or timed out"] == 1


def test_configure_tlc_only_skips_generic_table(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(CONFIG.split("[workflow.generic]")[0] + "[mutator]\nenabled = true\nfeedback_ratio = 0.5\n")
    configure(path, entries=200, seed=7, timeout=30, cpus=2, checkers='["tlc"]')
    text = path.read_text()
    assert 'checkers = ["tlc"]' in text and "max_entries = 200" in text
    assert "enabled = true\nfeedback_ratio = 0.0" in text


def test_configure_disables_mutator_without_tlc(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(CONFIG)
    configure(path, entries=200, seed=7, timeout=30, cpus=2, checkers='["generic"]')
    text = path.read_text()
    assert 'checkers = ["generic"]' in text
    assert "enabled = false\nfeedback_ratio = 0.0" in text


def test_corpus_id_is_order_independent_hash(tmp_path):
    p1, p2 = tmp_path / "a.sqlite", tmp_path / "b.sqlite"
    database(p1, [("b", "d", "tlc", "pass", None, None, 1), ("a", "d", "tlc", "pass", None, None, 1)])
    database(p2, [("a", "d", "tlc", "pass", None, None, 1), ("b", "d", "tlc", "pass", None, None, 1)])
    assert len(corpus_id(p1)) == 12 and corpus_id(p1) == corpus_id(p2)


def test_only_a_finding_against_tlc_clears_a_violation_dispute():
    assert clears("missed violation", "TLC defect") and clears("false violation", "TLC defect")
    assert not clears("missed violation", "documented difference")
    assert not clears("missed violation", "unresolved")
    assert not clears("kind differs", "TLC defect")


def test_summarize_oracle_finds_a_kind_difference_the_oracle_passes(tmp_path):
    path = tmp_path / "gbt.sqlite"
    database(
        path,
        [
            (hash, directory, stage, *record)
            for hash in ("a", "b")
            for directory, stage, *record in (
                ("02tlc-fail", "tlc", "fail", 75, None, None),
                ("02gen-fail", "generic", "fail", 75, None, None),
                ("03aggregator-pass", "aggregator", "pass", None, None, None),
            )
        ],
    )
    summary = summarize_oracle(
        path, stage="generic", nonzero=False, statuses={"a": (75, 76, False, (), ()), "b": (75, 76, False, (), ())}
    )
    assert summary["counts"]["kind differs"] == 2
    assert summary["kind_pairs"] == [["error", 75, "error", 76, 2]]
    assert summary["samples"]["kind differs"][0]["status"] == 76


def test_an_agreement_on_different_statuses_is_listed_and_a_declined_spec_is_unsupported(tmp_path):
    path = tmp_path / "corpus.sqlite"
    database(
        path,
        [
            ("a", "02tlc-fail", "tlc", "fail", 75, None, None),
            ("a", "02gen-fail", "generic", "fail", 75, None, None),
            ("b", "02tlc-pass", "tlc", "pass", None, None, 4),
            ("b", "02gen-crash", "generic", "crashed", None, None, None),
            ("c", "02tlc-fail", "tlc", "fail", 75, None, None),
            ("c", "02gen-crash", "generic", "crashed", None, None, None),
            ("d", "02tlc-fail", "tlc", "fail", 75, None, None),
            ("d", "02gen-crash", "generic", "crashed", None, None, None),
        ],
    )
    (tmp_path / "02gen-crash").mkdir()
    declined = "interpreter declined: ENABLED outside a state"
    for hash, status, message in (("b", 1, declined), ("c", 1, "panicked"), ("d", 255, declined)):
        text = f"WarpSpec exited with status {status}\nwarpspec: {message}\n"
        (tmp_path / "02gen-crash" / f"{hash}.stacktrace").write_text(text)
    summary = summarize(path, nonzero=False, statuses={"a": (255, 75, False, (), ())})
    assert (summary["counts"]["agree"], summary["counts"]["unsupported"], summary["counts"]["kind differs"]) == (2, 1, 1)
    assert summary["same_pairs"] == [["error", 255, "error", 75, 1], ["error", 75, "error", 255, 1]]
    assert summary["kind_pairs"] == [["error", 75, "error", 1, 1]]
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE expr (entryId INTEGER, name TEXT, occurrences INTEGER)")
        db.executemany("INSERT INTO expr VALUES (?, ?, 1)", [(3, "Enabled"), (7, "Choose")])
    assert corpus_profile(path)["unsupported"] == {"Enabled": 1}


@pytest.mark.parametrize("summary_of", [summarize, lambda path, **kwargs: summarize_oracle(path, stage="generic", **kwargs)])
def test_a_declined_numeral_agrees_only_where_tlc_rejects_it(tmp_path, summary_of):
    path = tmp_path / "corpus.sqlite"
    message = "warpspec: interpreter declined: the numeral 2147483649, outside TLC's 32-bit integers"
    database(
        path,
        [
            ("a", "02tlc-fail", "tlc", "fail", 75, None, None),
            ("a", "02gen-crash", "generic", "crashed", None, None, None),
            ("a", "03aggregator-fail", "aggregator", "fail", None, None, None),
            # FuzzTLA records exit 1 on an integer overflow as a failure with code 1.
            ("b", "02tlc-fail", "tlc", "fail", 75, None, None),
            ("b", "02gen-fail", "generic", "fail", 1, f"WarpSpec exited with status 1\n{message}", None),
            ("c", "02tlc-pass", "tlc", "pass", None, None, 4),
            ("c", "02gen-crash", "generic", "crashed", None, None, None),
            ("c", "03aggregator-fail", "aggregator", "fail", None, None, None),
        ],
    )
    (tmp_path / "02gen-crash").mkdir()
    for hash in ("a", "c"):
        (tmp_path / "02gen-crash" / f"{hash}.stacktrace").write_text(f"WarpSpec exited with status 1\n{message}\n")
    summary = summary_of(path, nonzero=False)
    assert (summary["counts"]["agree"], summary["counts"]["unsupported"]) == (2, 1)
    assert summary["same_pairs"] == [["error", 75, "unsupported", 1, 2]]
