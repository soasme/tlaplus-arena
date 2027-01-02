import json
import re
from dataclasses import replace

import pytest

from arena import charts, coverage, report, site
from arena.outcome import OUTCOMES, VERDICTS
from arena.registry import load


def test_feature_cell_marks_agreement():
    assert '<span class="agree">agree</span>' in site.feature_cell({"outcome": "agree"})
    for outcome in ("error disputed", "unsupported", "timeout"):
        assert f'<span class="non-agree">{outcome}</span>' in site.feature_cell({"outcome": outcome})
    assert site.feature_cell(None) == site.td("—", "")


def run(model, outcome, seconds, rss=100.0, *, generated=10, states=3, depth=4):
    return {
        "model": model,
        "status": 0,
        "seconds": seconds,
        "cpu_seconds": seconds,
        "rss_mb": rss,
        "generated": generated,
        "states": states,
        "depth": depth,
        "outcome": outcome,
        "output": "" if outcome == "agree" else "Error: x is undefined",
    }


def results(tmp_path):
    root = tmp_path / "results"
    (root / "conformance").mkdir(parents=True)
    (root / "examples").mkdir()
    counts = {**dict.fromkeys(OUTCOMES, 0), "agree": 990, "unsupported": 6, "missed violation": 2, "crash": 2}
    sample = {
        "hash": "ab" * 32,
        "tlc": "violation",
        "got": "pass",
        "tlc_states": None,
        "states": 4,
        "detail": "",
        "judgment": "checker defect",
        "document": "manyan-001.md",
        "module": "---- MODULE FuzzInput ----\n====",
    }
    (root / "conformance" / "manyan.json").write_text(
        json.dumps(
            {
                "checker": "manyan",
                "revision": "7d0b682d6bd2",
                "fuzztla": "ae70e39bfce8",
                "tlc": "ee917f6",
                "machine": "Linux x86_64, 4 CPUs",
                "date": "2026-12-11",
                "entries": 1000,
                "seed": 1,
                "timeout": 60,
                "counts": counts,
                "judgments": {"checker defect": 1, "TLC defect": 1, "documented difference": 0, "unresolved": 0},
                "excluded": {"TLC crashed or timed out": 3, "not checked by both": 0},
                "samples": {"missed violation": [sample]},
            }
        )
    )
    solved = [run(f"X/{i}", "agree", 1.0) for i in range(7)]  # so that each solves 90% and is timed
    for checker, runs in {
        "manyan": [run("A/A", "agree", 0.5, 50), run("B/B", "missed violation", 1.0), run("C/C", "agree", 1.0), *solved],
        "tlc": [run("A/A", "agree", 2.0, 200), run("B/B", "agree", 2.0), run("C/C", "false violation", 1.0), *solved],
    }.items():
        (root / "examples" / f"{checker}.json").write_text(
            json.dumps(
                {
                    "checker": checker,
                    "revision": "7d0b682d6bd2",
                    "examples": "ca168055339d",
                    "machine": "Linux x86_64, 4 CPUs",
                    "date": "2026-12-11",
                    "workers": 1,
                    "timeout": 300,
                    "max_runtime": "00:01:00",
                    "expected": {
                        "A/A": ["pass", 3],
                        "B/B": ["violation", None],
                        "C/C": ["pass", 3],
                        **{r["model"]: ["pass", 3] for r in solved},
                    },
                    "runs": runs,
                }
            )
        )
    (root / "findings.json").write_text(
        json.dumps(
            {
                "fuzztla": "ae70e39bfce8",
                "findings": [
                    {
                        "id": "manyan-001",
                        "path": "findings/manyan/manyan-001.md",
                        "state": "open",
                        "labels": ["manyan"],
                        "title": "Manyan misreads `x'`",
                    }
                ],
            }
        )
    )
    return root


def test_examples_scores_each_checker_on_its_own(tmp_path):
    data = report.load(results(tmp_path))
    s = report.examples(data["examples"]["manyan"])
    assert (s["total"], s["solved"], s["groups"]["disputed"]) == (10, 9, 1)


def test_performance_counts_only_the_models_every_checker_solves(tmp_path):
    data = report.load(results(tmp_path))
    assert report.performance(data["examples"]) == (
        8,
        {
            "manyan": {
                "cpu_seconds": 7.5,
                "cpu_range": None,
                "seconds": 7.5,
                "seconds_range": None,
                "rss_mb": 100,
                "rss_range": None,
                "depth": 4,
                "generated": 80,
                "states": 24,
                "generated_per_min": 640.0,
                "distinct_per_min": 192.0,
                "exposes_metrics": True,
            },
            "tlc": {
                "cpu_seconds": 9.0,
                "cpu_range": None,
                "seconds": 9.0,
                "seconds_range": None,
                "rss_mb": 100,
                "rss_range": None,
                "depth": 4,
                "generated": 80,
                "states": 24,
                "generated_per_min": 60 * 80 / 9.0,
                "distinct_per_min": 160.0,
                "exposes_metrics": True,
            },
        },
    )


def test_a_checker_that_solves_too_few_is_not_timed(tmp_path):
    data = report.load(results(tmp_path))
    ex = data["examples"]
    ex["weak"] = {**ex["tlc"], "runs": [run("A/A", "agree", 1.0)] + [run(f"X/{i}", "crash", 1.0) for i in range(7)]}
    shared, perf = report.performance(ex)
    assert shared == 8 and perf["weak"] == {
        "cpu_seconds": None,
        "cpu_range": None,
        "seconds": None,
        "seconds_range": None,
        "rss_mb": None,
        "rss_range": None,
        "depth": None,
        "generated": None,
        "states": None,
        "generated_per_min": None,
        "distinct_per_min": None,
        "exposes_metrics": True,
    }


def test_results_older_than_exploration_metrics_do_not_claim_unexposed(tmp_path):
    data = report.load(results(tmp_path))
    for r in data["examples"]["tlc"]["runs"]:
        del r["generated"], r["depth"]
    _, perf = report.performance(data["examples"])
    assert perf["tlc"]["exposes_metrics"] is None
    assert perf["tlc"]["generated"] is None and perf["tlc"]["depth"] is None
    assert perf["tlc"]["states"] == 24 and perf["tlc"]["distinct_per_min"] == 160.0


def test_checker_that_does_not_expose_metrics_is_called_out(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    tla_rs = json.loads((root / "examples" / "tlc.json").read_text())
    tla_rs["checker"] = "tla-rs"
    tla_rs["runs"] = [
        run(r["model"], r["outcome"], r["seconds"], generated=None, states=None, depth=None) for r in tla_rs["runs"]
    ]
    (root / "examples" / "tla-rs.json").write_text(json.dumps(tla_rs))
    out = tmp_path / "site"
    site.build(root, out, load())
    perf_html = (out / "performance" / "index.html").read_text()
    assert "tla-rs does not expose these metrics" in perf_html
    assert "not exposed" in perf_html


def test_results_older_than_cpu_time_have_none(tmp_path):
    data = report.load(results(tmp_path))
    del data["examples"]["tlc"]["runs"][0]["cpu_seconds"]
    assert report.performance(data["examples"])[1]["tlc"]["cpu_seconds"] is None


def test_results_older_than_an_outcome_count_it_as_zero(tmp_path):
    data = report.load(results(tmp_path))
    del data["conformance"]["manyan"]["counts"]["out of memory"]
    assert report.conformance(data["conformance"]["manyan"])["counts"]["out of memory"] == 0


def test_legacy_violation_disputed_still_loads(tmp_path):
    data = report.load(results(tmp_path))
    data["conformance"]["manyan"]["counts"]["violation disputed"] = 3
    assert report.conformance(data["conformance"]["manyan"])["groups"]["disputed"] == 5
    data["examples"]["manyan"]["runs"][1]["outcome"] = "violation disputed"
    assert report.examples(data["examples"]["manyan"])["counts"]["missed violation"] == 1


def test_tlc_is_scored_on_the_disputes_settled_against_it(tmp_path):
    data = report.load(results(tmp_path))
    assert report.tlc_conformance(data["conformance"]) == {
        "total": 1000,
        "defects": 1,
        "per_1k": 1.0,
    }
    conf = report.conformance(data["conformance"]["manyan"])
    assert (conf["total"], conf["compared"], conf["excluded"]) == (1003, 1000, 3)
    assert conf["share"]["agree"] == 0.99


def test_site_shows_every_track(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)  # a local build, even in CI
    out = tmp_path / "site"
    site.build(results(tmp_path), out, load())
    home = (out / "index.html").read_text()
    assert "1.00" in home and "7.5" in home and "vs TLC" not in home  # defects per 1k, CPU time, no ratios
    assert "Confirmed defects per 1,000 generated modules" in home
    assert "<svg" in home and "data-tip=" in home
    page = (out / "checkers" / "manyan" / "index.html").read_text()
    assert "MODULE FuzzInput" in page and "<code>x&#x27;</code>" in page and "manyan-001.md" in page
    assert "<svg" in (out / "performance" / "index.html").read_text()
    assert 'id="findings-closed" aria-labelledby="findings-closed-tab" hidden' in page
    assert '<details id="run-B/B">' in page and "Error: x is undefined" in page
    assert 'href="../checkers/manyan/index.html#run-B/B"' in (out / "real-specs" / "index.html").read_text()
    assert "Built locally on" in home
    assert "author, Ju Lin (soasme), also writes Manyan" in home and "also writes Manyan" in page
    assert (out / "results" / "findings.json").exists() and (out / "CNAME").exists()
    for slug in (
        "conformance",
        "coverage",
        "real-specs",
        "performance",
        "findings",
        "methodology",
        "roadmap",
        "checkers/irontla",
        "checkers/tlc",
    ):
        assert (out / slug / "index.html").exists()
    assert "private held-out dataset" in (out / "roadmap" / "index.html").read_text().lower()


def test_charts_draw_the_winner_first():
    def order(svg: str) -> list[str]:
        return re.findall(r'class="t-label"[^>]*>([^<]+)<', svg)

    assert order(charts.bars([("a", 2.0, "2"), ("b", 1.0, "1"), ("c", None, "—")], "x")) == ["b", "a"]
    assert order(charts.bars([("a", 1.0, "1"), ("b", 2.0, "2")], "x", higher=True)) == ["b", "a"]
    assert order(charts.segmented([("a", {"s-1": 1, "s-2": 1}), ("b", {"s-1": 2, "s-2": 0})], {"s-1": "y", "s-2": "n"}, "x")) == [
        "b",
        "a",
    ]
    assert order(charts.counts([("a", {"s-1": 3}), ("b", {"s-1": 1})], {"s-1": "n"}, "x")) == ["b", "a"]
    ramped = charts.bars([("slow", 10.0, "10 s"), ("mid", 5.0, "5 s"), ("fast", 1.0, "1 s")], "x", scale=True)
    assert "hsl(140, var(--ramp-s), var(--ramp-l))" in ramped
    assert "hsl(70, var(--ramp-s), var(--ramp-l))" in ramped
    assert "hsl(0, var(--ramp-s), var(--ramp-l))" in ramped


def test_pages_name_the_ci_run_that_built_them(tmp_path, monkeypatch):
    for k, v in {
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REPOSITORY": "soasme/tlaplus-arena",
        "GITHUB_RUN_ID": "42",
        "GITHUB_SHA": "54d63f5" + "0" * 33,
    }.items():
        monkeypatch.setenv(k, v)
    out = tmp_path / "site"
    site.build(results(tmp_path), out, load())
    home = (out / "index.html").read_text()
    assert 'href="https://github.com/soasme/tlaplus-arena/actions/runs/42">workflow run 42' in home
    assert "<code>54d63f5</code>" in home and "/tree/gh-pages/results" in home


def test_performance_separates_exhaustive_from_counterexample(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    # Make manyan also agree on B/B (the violation model) so both checkers share 8 pass + 1 violation.
    manyan = json.loads((root / "examples" / "manyan.json").read_text())
    manyan["runs"][1]["outcome"] = "agree"
    (root / "examples" / "manyan.json").write_text(json.dumps(manyan))
    data = report.load(root)
    assert report.performance(data["examples"], kind="pass")[0] == 8
    viol_n, viol_perf = report.performance(data["examples"], kind="violation")
    assert viol_n == 1 and viol_perf["manyan"]["cpu_seconds"] == 1.0 and viol_perf["tlc"]["cpu_seconds"] == 2.0
    out = tmp_path / "site"
    site.build(root, out, load())
    perf_html = (out / "performance" / "index.html").read_text()
    assert 'id="summary">Exhaustive verification' in perf_html
    assert 'id="counterexamples">Counterexample discovery' in perf_html


def test_multiworker_parity_detects_outcome_and_state_diffs(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    single = json.loads((root / "examples" / "manyan.json").read_text())
    multi = {**single, "workers": 4, "runs": [dict(r) for r in single["runs"]]}
    multi["runs"][0]["states"] = 99  # state diff on A/A (pass)
    multi["runs"][2]["outcome"] = "crash"  # outcome diff on C/C
    (root / "multiworker").mkdir()
    (root / "multiworker" / "manyan.json").write_text(json.dumps(multi))
    p = report.multiworker_parity(single, multi)
    assert (p["workers"], p["compared"], p["matched"], p["outcome_diff"], p["state_diff"]) == (4, 10, 8, 1, 1)
    out = tmp_path / "site"
    site.build(root, out, load())
    assert 'id="multiworker">Multi-worker correctness' in (out / "real-specs" / "index.html").read_text()


def test_feature_manifest_and_coverage_page(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    feats = coverage.load_features()
    assert len(feats) >= 20
    for f in feats:
        assert (coverage.FEATURES_DIR / f.module).exists()
        assert (coverage.FEATURES_DIR / f.config).exists()
        assert f.expected in VERDICTS
    root = results(tmp_path)
    (root / "coverage").mkdir()
    (root / "coverage" / "manyan.json").write_text(
        json.dumps(
            {
                "checker": "manyan",
                "revision": "abc123",
                "machine": "Linux",
                "date": "2026-12-18",
                "features": [{"id": "quantifiers", "category": "Language constructs", "name": "Quantifiers and CHOOSE"}],
                "runs": [{"feature": "quantifiers", "outcome": "agree"}],
            }
        )
    )
    out = tmp_path / "site"
    site.build(root, out, load())
    cov_html = (out / "coverage" / "index.html").read_text()
    assert 'id="features">Feature coverage matrix' in cov_html
    assert "Quantifiers and CHOOSE" in cov_html


def test_conformance_page_verifies_shared_corpus_id(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    conf = json.loads((root / "conformance" / "manyan.json").read_text())
    (root / "conformance" / "manyan.json").write_text(json.dumps({**conf, "corpus_id": "deadbeef1234"}))
    (root / "conformance" / "tlx.json").write_text(json.dumps({**conf, "checker": "tlx", "corpus_id": "deadbeef1234"}))
    out = tmp_path / "site"
    site.build(root, out, load())
    assert "shared corpus <code>deadbeef1234</code>" in (out / "conformance" / "index.html").read_text()

    (root / "conformance" / "tlx.json").write_text(
        json.dumps({**conf, "checker": "tlx", "corpus_id": "cafebabe5678", "seed": 99999999})
    )
    site.build(root, out, load())
    html = (out / "conformance" / "index.html").read_text()
    assert "not identical across checkers" in html and f"seeds <code>{conf['seed']}</code>, <code>99999999</code>" in html


def test_conformance_page_renders_gbt_and_mt_separately(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    conf = json.loads((root / "conformance" / "manyan.json").read_text())
    for track in ("gbt", "mt"):
        (root / track).mkdir()
        (root / track / "manyan.json").write_text(json.dumps({**conf, "how": track}))
    out = tmp_path / "site"
    site.build(root, out, load())
    html = (out / "conformance" / "index.html").read_text()
    assert 'id="pbt">Differential conformance (PBT)' in html
    assert 'id="gbt">Graph-based testing (GBT)' in html
    assert 'id="mt">Metamorphic testing (MT)' in html


def test_conformance_campaigns_sort_checkers_by_agreement_share(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    base = json.loads((root / "conformance" / "manyan.json").read_text())
    for track, scores in {
        "conformance": {"everystate": (90, 100), "manyan": (99, 100), "tlx": (950, 1000)},
        "gbt": {"everystate": (99, 100), "manyan": (95, 100), "tlx": (900, 1000)},
        "mt": {"everystate": (90, 100), "manyan": (90, 100), "tlx": (990, 1000)},
    }.items():
        (root / track).mkdir(exist_ok=True)
        for cid, (agree, total) in scores.items():
            counts = {**dict.fromkeys(OUTCOMES, 0), "agree": agree, "unsupported": total - agree}
            (root / track / f"{cid}.json").write_text(
                json.dumps({**base, "checker": cid, "counts": counts, "entries": total, "samples": {}})
            )
    out = tmp_path / "site"
    site.build(root, out, load())
    html = (out / "conformance" / "index.html").read_text()
    for track, expected in {
        "pbt": ["manyan", "tlx", "everystate"],
        "gbt": ["everystate", "manyan", "tlx"],
        "mt": ["tlx", "everystate", "manyan"],
    }.items():
        tbody = html.split(f'id="{track}"', 1)[1].split("<tbody>", 1)[1].split("</tbody>", 1)[0]
        ids = re.findall(r'checkers/([^/]+)/index\.html">', tbody)
        assert ids[:3] == expected
        assert len(ids) > 3  # checkers without results follow the measured checkers


def test_conformance_page_shows_corpus_constructs_when_present(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    conf = json.loads((root / "conformance" / "manyan.json").read_text())
    conf["corpus"] = {"constructs": {"SetEnum": 500, "Choose": 120}, "unsupported": {"Choose": 4}}
    conf["excluded_verdicts"] = {"crash": {"pass": 2, "error": 1}}
    (root / "conformance" / "manyan.json").write_text(json.dumps(conf))
    out = tmp_path / "site"
    site.build(root, out, load())
    html = (out / "conformance" / "index.html").read_text()
    assert 'id="corpus">Corpus coverage' in html
    assert 'id="excluded">Modules left out' in html
    assert "<code>SetEnum</code>" in html and "<code>Choose</code>" in html


def test_checker_revision_reads_fuzztla_version_file(tmp_path, monkeypatch):
    monkeypatch.setenv("FUZZTLA", str(tmp_path))
    (tmp_path / "generic").mkdir()
    (tmp_path / "generic" / "irontla.toml").write_text('[generic]\nexecutable = "../target/checkers/irontla/irontla"\n')
    staged = tmp_path / "target" / "checkers" / "irontla"
    staged.mkdir(parents=True)
    (staged / "VERSION").write_text("tag v0.16.0\ncommit 5b91dac5f619cbd7f8817953617c332ed7201331\n")
    assert load()["irontla"].revision() == "5b91dac5f619"
    assert load()["irontla"].version() == "v0.16.0"


def test_overview_highlights_robustness_and_is_fair_to_tlc(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    base = json.loads((root / "conformance" / "manyan.json").read_text())
    zero_judgments = {"checker defect": 0, "TLC defect": 0, "documented difference": 0, "unresolved": 0}
    specs = {
        "manyan": ({**dict.fromkeys(OUTCOMES, 0), "agree": 1000}, zero_judgments),
        "everystate": (
            {**dict.fromkeys(OUTCOMES, 0), "agree": 960, "crash": 39, "error disputed": 1},
            {**zero_judgments, "unresolved": 1},
        ),
        "tlx": (
            {**dict.fromkeys(OUTCOMES, 0), "agree": 820, "crash": 180},
            zero_judgments,
        ),
        "tla-rs": (
            {**dict.fromkeys(OUTCOMES, 0), "agree": 750, "unconfirmed": 150, "error disputed": 100},
            {**zero_judgments, "unresolved": 100},
        ),
    }
    for cid, (counts, judgments) in specs.items():
        (root / "conformance" / f"{cid}.json").write_text(
            json.dumps({**base, "checker": cid, "counts": counts, "judgments": judgments, "samples": {}})
        )
    out = tmp_path / "site"
    site.build(root, out, load())
    home = (out / "index.html").read_text()
    assert "Agree (PBT)" in home and "Unsupported + failed" in home and "Disputed (PBT)" in home
    assert "Conformance outcomes per checker (FuzzTLA PBT)" in home
    assert "Conformance failures per checker (FuzzTLA PBT)" in home
    assert "Confirmed defects per 1,000 generated modules" not in home  # omitted when all 0.00
    assert "kind of violation or error" in home
    assert "Disagrees with TLC: missed / false violation" in home
    assert "39 (3.90%)" in home and "180 (18.00%)" in home and "100 (100 unr.)" in home
    # Rank order: TLC pinned first, then Manyan (0 failures), everystate (39), tla-rs (150), tlx (180)
    tbody = home.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    row_names = re.findall(r'checkers/([^/]+)/index\.html">([^<]+)</a>', tbody)
    ids = [cid for cid, _ in row_names]
    assert ids[:5] == ["tlc", "manyan", "everystate", "tla-rs", "tlx"]
    # TLC row shows footnoted baseline cells (100.0%*, 0*, 0*, 0*) and 0.00 defects, with footnote noting excluded TLC runs.
    tlc_row = re.search(r"<tr><td><a href=\"checkers/tlc/index\.html\">TLC</a></td>.*?</tr>", tbody)
    assert tlc_row is not None
    assert (
        "100.0%<sup>*</sup>" in tlc_row.group(0) and tlc_row.group(0).count("0<sup>*</sup>") == 3 and ">0.00<" in tlc_row.group(0)
    )
    assert "3 in this campaign" in home


def test_scaling_shows_the_spread_and_claims_no_speedup(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)

    def one(model, workers, round, seconds, outcome="agree"):
        return {"model": model, "workers": workers, "round": round, "seconds": seconds, "outcome": outcome}

    data = {
        "machine": "Linux x86_64, 4 CPUs",
        "date": "2026-12-23",
        "rounds": 2,
        "runs": [
            one("A", 1, 0, 8),
            one("A", 1, 1, 10),
            one("A", 2, 0, 9),
            one("A", 2, 1, 4),
            one("C", 1, 0, 90),
            one("C", 2, 0, 1, "timeout"),
        ],
    }
    assert report.scaling(data) == {"models": 1, "total": 2, "seconds": {1: (9, 8, 10), 2: (6.5, 4, 9)}}
    root = results(tmp_path)
    (root / "scaling").mkdir()
    (root / "scaling" / "manyan.json").write_text(json.dumps(data))
    out = tmp_path / "site"
    site.build(root, out, load())
    html = (out / "performance" / "index.html").read_text()
    assert "6.5 (tie)" in html and "4.0 to 9.0" in html and "×" not in html


def test_timing_rounds_give_medians_spread_and_shared_places(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    (root / "timing").mkdir()
    models = [r["model"] for r in json.loads((root / "examples" / "manyan.json").read_text())["runs"] if r["outcome"] == "agree"]
    for id, each in {"manyan": (1.0, 1.2, 2.0), "tlc": (1.1, 1.3, 1.4), "tlx": (5.0, 5.0, 5.0)}.items():
        if id == "tlx":
            (root / "examples" / "tlx.json").write_text((root / "examples" / "manyan.json").read_text())
        runs = [{**run(m, "agree", s), "round": i} for i, s in enumerate(each) for m in models]
        data = {"checker": id, "machine": "Linux", "date": "2026-12-23", "rounds": 3, "runs": runs}
        (root / "timing" / f"{id}.json").write_text(json.dumps(data))
    shared, perf = report.performance(report.load(root)["timing"])
    # B/B is a model manyan misses, so no checker is timed on it.
    assert shared == len(models)
    assert perf["manyan"]["cpu_seconds"] == pytest.approx(1.2 * shared)
    assert perf["manyan"]["cpu_range"] == pytest.approx((shared, 2.0 * shared))
    assert report.ranks(perf, "cpu_range") == {"manyan": "1=", "tlc": "1=", "tlx": "3"}
    out = tmp_path / "site"
    site.build(root, out, load())
    html = (out / "performance" / "index.html").read_text()
    assert "for 3 rounds" in html and "#1= · " in html
    home = (out / "index.html").read_text()
    assert "#1=" in home and f"{shared:.1f} to {2.0 * shared:.1f}" in home
    assert "Being re-run" not in html
    # A checker held at its published results while the timed run has a newer revision of it.
    manyan = json.loads((root / "timing" / "manyan.json").read_text())
    (root / "timing" / "manyan.json").write_text(json.dumps({**manyan, "revision": "new"}))
    site.build(root, out, load())
    assert "Being re-run: Manyan." in (out / "performance" / "index.html").read_text()


def test_overlapping_ranges_never_get_different_places():
    perf = {id: {"r": r} for id, r in {"a": (1, 3), "b": (2, 5), "c": (4, 6), "d": (7, 8)}.items()}
    assert report.ranks(perf, "r") == {"a": "1=", "b": "1=", "c": "1=", "d": "4"}


def test_left_out_models_are_listed_with_their_reason(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    out = tmp_path / "site"
    site.build(results(tmp_path), out, load())
    for page in ("index.html", "real-specs/index.html"):
        html = (out / page).read_text()
        assert "<code>ewd840/EWD840_json</code>" in html and "3ebc60ced" in html


def test_a_sample_shows_both_exit_statuses():
    shown = site.sample(
        load()["manyan"],
        {
            "hash": "0" * 8,
            "tlc": "violation",
            "got": "violation",
            "tlc_status": 12,
            "status": 11,
            "tlc_states": None,
            "states": None,
            "detail": "",
            "judgment": "",
            "module": "",
        },
    )
    assert "TLC violation, exit 12" in shown and "violation, exit 11" in shown


def test_the_kind_section_names_each_checkers_commonest_exit_status_pairs():
    pairs = [["error", 255, "error", 75, 9], ["violation", 12, "violation", 11, 1]]
    shown = site.kind_section(load(), {"tlx": {"kind_pairs": pairs, "unknown_kinds": 2}, "manyan": {}})
    assert "error, exit 255 (general error)" in shown and "violation, exit 11 (deadlock)" in shown
    assert "9 of 10" in shown and "tlx 2." in shown


def test_the_unranked_note_says_why_a_checker_that_exits_1_has_no_place():
    checkers = load()
    checkers["tla-rs"] = replace(checkers["tla-rs"], errors="nonzero")
    c = {"corpus_id": "c", "counts": {"agree": 1}}
    data = {"conformance": {"tla-rs": c, "manyan": c}, "gbt": {"manyan": c}}
    assert "tla-rs, because it exits 1 for every failure" in site.unranked_note(checkers, data)


def test_an_unstable_checker_is_marked_beside_its_name():
    checkers = load()
    assert "unstable, see #21" in site.name_cell(checkers["warpspec"])
    assert "unstable" not in site.name_cell(checkers["manyan"])


def test_the_corpus_page_lists_each_model_and_marks_a_configured_deadlock(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    tier = root / "corpus" / "raft"
    tier.mkdir(parents=True)
    for checker, seconds in (("tlc", 3.0), ("manyan", 1.0)):
        (tier / f"{checker}.json").write_text(
            json.dumps(
                {
                    "date": "2026-12-27",
                    "sources": [{"repo": "https://github.com/a/raft", "commit": "c" * 40, "license": "MIT"}],
                    "expected": {"raft/Raft": ["violation", None]},
                    "notes": {"raft/Raft": "deadlock (as configured)"},
                    "limits": {"raft/Raft": 90},
                    "runs": [run("raft/Raft", "agree", seconds)],
                }
            )
        )
    out = tmp_path / "site"
    site.build(root, out, load())
    html = (out / "corpus" / "index.html").read_text()
    assert "deadlock (as configured)" in html and "1/1" in html and "90 s" in html and "ccccccc" in html
    assert "100 MB" not in html  # each checker ran on its own runner, so no time is shown
    timed = root / "corpus-timing" / "raft"
    timed.mkdir(parents=True)
    for checker, each in (("tlc", (3.0, 3.5)), ("manyan", (1.0, 1.5))):
        runs = [{**run("raft/Raft", "agree", s), "round": i} for i, s in enumerate(each)]
        (timed / f"{checker}.json").write_text(json.dumps({"rounds": 2, "date": "2026-12-27", "runs": runs}))
    site.build(root, out, load())
    html = (out / "corpus" / "index.html").read_text()
    assert "1.2 s · 100 MB" in html and "1.0 to 1.5" in html and "#1" in html


def test_a_checker_without_fuzztla_data_keeps_its_page_and_its_place(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    conf = json.loads((root / "conformance" / "manyan.json").read_text())
    for track in ("conformance", "gbt", "mt"):
        (root / track).mkdir(exist_ok=True)
        for id in ("manyan", "tlx"):
            (root / track / f"{id}.json").write_text(json.dumps({**conf, "checker": id}))
    (root / "examples" / "tlx.json").write_text((root / "examples" / "manyan.json").read_text())

    def build(name):
        out = tmp_path / name
        site.build(root, out, load())
        # The sidebar lists the checkers by rank, and tlx has none without its campaigns.
        return {
            str(p.relative_to(out)): re.sub(r"<nav class=\"sidebar\".*?</nav>", "", p.read_text(), flags=re.S)
            for p in out.rglob("*.html")
        }

    full = build("full")
    for track in ("conformance", "gbt", "mt"):
        (root / track / "tlx.json").unlink()
    without = build("without")

    def sections(html):
        return re.split(r'(?=<h2 id=")', html.split('<footer class="provenance">')[0])

    before, after = (sections(pages["checkers/tlx/index.html"]) for pages in (full, without))
    assert [a == b for a, b in zip(before, after, strict=True)] == [True, False, True, True, True, False]
    assert after[-1].startswith('<h2 id="fuzztla">FuzzTLA report</h2><p>No FuzzTLA run yet.</p>')
    # The Conformance page keeps it in all four tables: PBT, its disputes, GBT and MT.
    conformance = without["conformance/index.html"]
    rows = re.findall(r"<tr><td><a href=\"../checkers/tlx/index.html\">tlx</a></td>(.*?)</tr>", conformance)
    assert len(rows) == 4 and all("No FuzzTLA run yet" in row for row in rows)
    # These add up every campaign, or list them; each other page is byte for byte the same.
    aggregate = {"index.html", "conformance/index.html", "coverage/index.html", "checkers/tlc/index.html", "report/index.html"}
    assert full.keys() == without.keys()
    assert {p for p in full if full[p] != without[p]} <= aggregate | {"checkers/tlx/index.html"}
    for page in ("index.html", "coverage/index.html", "real-specs/index.html", "performance/index.html"):
        assert "checkers/tlx/index.html" in without[page]


@pytest.mark.parametrize("track", ["conformance", "examples", "coverage", "findings.json"])
def test_each_section_says_when_its_data_is_missing(tmp_path, monkeypatch, track):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    (root / "timing").mkdir()
    runs = [{**run("A/A", "agree", 1.0), "round": 0}]
    (root / "timing" / "manyan.json").write_text(json.dumps({"rounds": 1, "machine": "Linux", "date": "d", "runs": runs}))
    path = root / track
    for p in path.glob("*.json") if path.is_dir() else [path] if path.exists() else []:
        p.unlink()
    out = tmp_path / "site"
    site.build(root, out, load())
    page = (out / "checkers" / "manyan" / "index.html").read_text()
    said = {
        "conformance": "No FuzzTLA run yet.",
        "examples": "No performance run yet.",
        "coverage": "No feature coverage run yet.",
        "findings.json": "None filed.",
    }
    assert said[track] in page
    assert all(f'<h2 id="{id}">' in page for id in ("performance", "coverage", "conformance", "fuzztla"))


def test_a_checker_page_times_each_model_beside_tlc(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    (root / "timing").mkdir()
    models = [r["model"] for r in json.loads((root / "examples" / "manyan.json").read_text())["runs"] if r["outcome"] == "agree"]
    for id, seconds in (("manyan", 0.5), ("tlc", 2.0)):
        runs = [{**run(m, "agree", seconds, states=100), "round": 0} for m in models]
        (root / "timing" / f"{id}.json").write_text(json.dumps({"rounds": 1, "machine": "Linux", "date": "d", "runs": runs}))
    out = tmp_path / "site"
    site.build(root, out, load())
    page = (out / "checkers" / "manyan" / "index.html").read_text()
    perf = page.split('<h2 id="performance">')[1].split('<h2 id="coverage">')[0]
    assert "distinct states / s" in perf and 'data-v="200.0"' in perf and 'data-v="50.0"' in perf  # 100 states in 0.5 s and 2 s


def test_measured_versions_show_actual_revisions_and_release_versions(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = results(tmp_path)
    checkers = load()
    checker = checkers["manyan"]
    revision = checker.commit[:12]
    version = checker.release_version(revision)
    assert version == "0.40.2"
    for track in ("examples", "conformance"):
        path = root / track / "manyan.json"
        old = json.loads(path.read_text())
        path.write_text(json.dumps({**old, "revision": revision}))

    out = tmp_path / "site"
    site.build(root, out, checkers)
    home = (out / "index.html").read_text()
    conf = (out / "conformance/index.html").read_text()
    page = (out / "checkers/manyan/index.html").read_text()
    for html in (home, conf, page):
        assert f"{version} (" in html
        assert f'<a href="{checker.repo}/commit/{revision}"><code>{revision[:7]}</code></a>' in html
    assert "Measured versions" in page
    assert "PBT, Real specs" in page
    assert "No recorded revision yet." in (out / "checkers/bboxy450-tlc/index.html").read_text()

    # The next pin does not relabel older results, and the timing run may be a third revision.
    checkers["manyan"] = replace(checker, commit="f" * 40)
    path = root / "examples/manyan.json"
    old = json.loads(path.read_text())
    path.write_text(json.dumps({**old, "revision": "abc123456789", "version": "v0.1.2"}))
    (root / "timing").mkdir()
    (root / "timing/manyan.json").write_text(json.dumps({**old, "revision": "def123456789", "rounds": 1}))
    site.build(root, out, checkers)
    home = (out / "index.html").read_text()
    page = (out / "checkers/manyan/index.html").read_text()
    assert 'checkers/manyan/index.html#versions">Mixed (3)' in home
    assert "v0.1.2 (" in page
    assert revision in page and "def123456789" in page and "abc123456789" in page
    assert version + " (" not in page
    assert "f" * 12 not in page

    # An old result without a recorded version, measured at the current pin, gets that pin's version.
    checkers["manyan"] = checker
    path.write_text(json.dumps({k: v for k, v in {**old, "revision": revision}.items() if k != "version"}))
    site.build(root, out, checkers)
    assert "0.40.2 (" in (out / "checkers/manyan/index.html").read_text()


def test_temporal_properties_have_their_own_row():
    runs = [{"model": m, "outcome": o} for m, o in (("A", "agree"), ("B", "bad trace"), ("C", "timeout"), ("D", "crash"))]
    assert report.temporal(runs, "model", {"A", "B", "C"}) == {
        "agree": 1,
        "unsupported": 0,
        "failed": 1,
        "disputed": 1,
        "bad trace": 1,
        "total": 3,
    }
    assert report.temporal(runs, "model", set()) is None
    checkers = load()
    feature = [{"feature": "live_no_fairness", "outcome": "missed violation"}, {"feature": "sets", "outcome": "agree"}]
    data = {"coverage": {"manyan": {"runs": feature}}, "examples": {}, "temporal": set()}
    section = site.temporal_section(checkers, data)
    assert "Temporal properties" in section and ">0/1<" in section


def many(tmp_path):
    """Results of five checkers, whose files hold their rows out of order."""
    root = results(tmp_path)
    conf = json.loads((root / "conformance" / "manyan.json").read_text())
    clean = {**dict.fromkeys(OUTCOMES, 0), "agree": 1000}
    for id in ("tlx", "everystate"):  # equal, so they share a place and go by name
        (root / "conformance" / f"{id}.json").write_text(json.dumps({**conf, "checker": id, "counts": clean}))
        (root / "examples" / f"{id}.json").write_text((root / "examples" / "manyan.json").read_text())
    base = json.loads((root / "examples" / "manyan.json").read_text())
    models = [r["model"] for r in base["runs"] if r["outcome"] == "agree"]
    (root / "timing").mkdir()
    # manyan and tlc overlap, tlx is slower, and everystate slowest: so the names come after the places.
    for id, each in {
        "manyan": (1.0, 1.2, 2.0),
        "tlc": (1.1, 1.3, 1.4),
        "tlx": (5.0, 5.0, 5.0),
        "everystate": (9.0, 9.0, 9.0),
    }.items():
        runs = [{**run(m, "agree", s), "round": i} for i, s in enumerate(each) for m in models]
        date = "2026-12-23" if id == "manyan" else "2026-12-20"
        data = {"checker": id, "machine": "Linux", "date": date, "rounds": 3, "runs": runs}
        (root / "timing" / f"{id}.json").write_text(json.dumps({**data, "revision": "a" * 12} if id == "manyan" else data))
    (root / "gbt").mkdir()
    (root / "gbt" / "manyan.json").write_text(json.dumps({**conf, "how": "gbt", "revision": "b" * 12, "date": "2026-12-01"}))
    for id in ("tlx", "everystate"):  # a checker is ranked on PBT and GBT alike
        (root / "gbt" / f"{id}.json").write_text(json.dumps({**conf, "checker": id, "how": "gbt", "counts": clean}))
    tier = root / "corpus" / "raft"
    tier.mkdir(parents=True)
    names = ["raft/Zed", "raft/Alpha", "raft/Mid"]
    sources = [{"repo": f"https://github.com/{owner}/raft", "commit": "c" * 40, "license": "MIT"} for owner in ("zed", "alpha")]
    for id in ("tlc", "manyan"):
        (tier / f"{id}.json").write_text(
            json.dumps(
                {
                    "date": "2026-12-27",
                    "sources": sources,
                    "expected": {name: ["pass", 3] for name in names},
                    "notes": {},
                    "limits": dict.fromkeys(names, 90),
                    "runs": [run(name, "agree", 1.0) for name in names],
                }
            )
        )
    found = json.loads((root / "findings.json").read_text())
    found["findings"] = [
        {**found["findings"][0], "id": f"manyan-00{n}", "path": f"findings/manyan/manyan-00{n}.md"} for n in (3, 1, 2)
    ]
    (root / "findings.json").write_text(json.dumps(found))
    return root


def page_ids(html):
    """The checkers in the rows of a page's first table, in row order."""
    tbody = html.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    return re.findall(r'<tr><td[^>]*><a href="[^"]*checkers/([^/]+)/index\.html">', tbody)


def test_checkers_are_listed_by_rank_then_name(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = many(tmp_path)
    out = tmp_path / "site"
    site.build(root, out, load())
    home = page_ids((out / "index.html").read_text())
    # TLC, the reference, then the ranks: everystate and tlx tie, so by name, then manyan, which misses violations.
    assert home[:4] == ["tlc", "everystate", "tlx", "manyan"]
    # Every checker without a place follows, by name.
    assert home[4:] == sorted(home[4:], key=lambda id: load()[id].name.casefold())
    for page in ("coverage", "real-specs"):
        assert page_ids((out / page / "index.html").read_text())[:4] == home[:4]
    # The Findings table keeps its chart's order, the fewest first.
    findings = page_ids((out / "findings" / "index.html").read_text())
    assert sorted(findings[-2:]) == ["manyan", "manyan-jit"]  # the binary's findings count for both


def test_the_performance_page_lists_checkers_by_cpu_place(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    out = tmp_path / "site"
    site.build(many(tmp_path), out, load())
    # manyan and tlc share place 1 and go by name; tlx is third and everystate fourth, though it leads by name.
    assert page_ids((out / "performance" / "index.html").read_text())[:4] == ["manyan", "tlc", "tlx", "everystate"]


def test_versions_are_newest_first(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    out = tmp_path / "site"
    site.build(many(tmp_path), out, load())
    versions = (out / "checkers" / "manyan" / "index.html").read_text().split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    # Timing (2026-12-23), then the results of 2026-12-11, then GBT (2026-12-01).
    assert re.findall(r"<code>(\w+)</code>", versions) == ["a" * 12, "7d0b682d6bd2", "b" * 12]


def test_models_and_findings_are_listed_by_name(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    out = tmp_path / "site"
    site.build(many(tmp_path), out, load())
    corpus = (out / "corpus" / "index.html").read_text()
    assert re.findall(r"raft/<wbr>(\w+)", corpus) == ["Alpha", "Mid", "Zed"]
    assert corpus.index("alpha/raft") < corpus.index("zed/raft")
    page = (out / "checkers" / "manyan" / "index.html").read_text()
    assert re.findall(r"<code>(manyan-\d+)</code>", page) == ["manyan-001", "manyan-002", "manyan-003"]


def test_charts_break_a_tie_by_name():
    parts = {"a": 1, "b": 1}
    rows = [("tlx", parts), ("TLC", parts), ("everystate", parts)]
    for chart in (charts.segmented(rows, {"a": "a", "b": "b"}, "x"), charts.counts(rows, {"a": "a", "b": "b"}, "x")):
        assert [chart.index(name) for name in ("everystate", "TLC", "tlx")] == sorted(
            chart.index(n) for n in ("everystate", "TLC", "tlx")
        )
    bars = charts.bars([("tlx", 1.0, "1"), ("TLC", 1.0, "1"), ("everystate", 1.0, "1")], "x")
    assert bars.index("everystate") < bars.index("TLC") < bars.index("tlx")


def reversed_order(value):
    """Every mapping and every list of records of `value` in the opposite order."""
    if isinstance(value, dict):
        return {key: reversed_order(item) for key, item in reversed(value.items())}
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return [reversed_order(item) for item in reversed(value)]
    return value


def test_the_site_does_not_depend_on_the_order_of_its_results(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    root = many(tmp_path)
    site.build(root, tmp_path / "sorted", load())
    original = report.load
    monkeypatch.setattr(report, "load", lambda results: reversed_order(original(results)))
    site.build(root, tmp_path / "shuffled", load())
    pages = sorted(p.relative_to(tmp_path / "sorted") for p in (tmp_path / "sorted").rglob("*.html"))
    assert pages
    assert [p for p in pages if (tmp_path / "sorted" / p).read_text() != (tmp_path / "shuffled" / p).read_text()] == []


def test_every_page_links_the_contributing_guide(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    out = tmp_path / "site"
    site.build(results(tmp_path), out, load())
    pages = list(out.rglob("*.html"))
    assert pages and all("/blob/main/CONTRIBUTING.md" in p.read_text() for p in pages)
