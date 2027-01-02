"""Build the arena site from the result files."""

from __future__ import annotations

import html
import os
import re
import shutil
import time
from pathlib import Path

import markdown

from . import charts, corpus, order, report, theme
from .coverage import FEATURES_DIR, load_features
from .examples import has_property
from .examples import one_worker as one_worker_models
from .examples import temporal as temporal_models
from .outcome import GROUPS, JUDGMENTS, OUTCOMES, VERDICTS
from .registry import ROOT, Checker, ci_run

SEEDS_NOTE = (
    "<p>From the run of 2026-12-26, seeds are fixed "
    '(<a href="https://github.com/soasme/tlaplus-arena/pull/15">#15</a>); earlier weeks are not directly comparable.</p>'
)
FINDINGS_URL = "https://github.com/tlaplus/fuzztla/blob/main/"
GROUP_NAMES = {
    "g-agree": "agree",
    "g-unsupported": "unsupported",
    "g-failed": "crash, timeout, out of memory or unconfirmed",
    "g-disputed": "disputed",
}
JUDGMENT_NAMES = {f"j-{i}": j for i, j in enumerate(JUDGMENTS)}
DISCLOSED_REPO = "https://github.com/soasme/manyan"
# Shown on the overview and on Manyan's page; the README and docs/methodology.md say it too.
DISCLOSURE = (
    "The arena's author, Ju Lin (soasme), also writes Manyan, one of the checkers measured here. "
    "Nobody else has reproduced Manyan's numbers yet, and a third-party reproduction is wanted."
)
TABS = [
    ("", "Overview"),
    ("conformance", "Conformance"),
    ("coverage", "Coverage"),
    ("real-specs", "Real specs"),
    ("corpus", "Corpus"),
    ("performance", "Performance"),
    ("findings", "Findings"),
    ("methodology", "Methodology"),
    ("roadmap", "Roadmap"),
]
e = html.escape
NUM = ' class="num"'


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def td(text: object, sort: object = None, cls: str = "num") -> str:
    v = "" if sort is None else f' data-v="{sort}"'
    return f'<td class="{cls}"{v}>{text}</td>'


def table(head: list[str], rows: list[str], *, text: int = 1) -> str:
    """A sortable table whose first `text` columns hold text and the others numbers."""
    ths = "".join(f'<th{NUM if i >= text else ""} data-sort="{i}">{h}</th>' for i, h in enumerate(head))
    body = "".join(f"<tr>{r}</tr>" for r in rows)
    return f'<div class="table-wrap"><table><thead><tr>{ths}</tr></thead><tbody>{body}</tbody></table></div>'


def unstable_note(c: Checker) -> str:
    """The marker beside a checker whose results vary between runs, or nothing."""
    if not c.unstable:
        return ""
    return f' <span class="muted">(<a href="{e(c.unstable)}">unstable, see #{e(c.unstable.rsplit("/", 1)[1])}</a>)</span>'


def checker_link(c: Checker) -> str:
    return f'<a href="{{ROOT}}checkers/{c.id}/index.html">{e(c.name)}</a>'


def name_cell(c: Checker) -> str:
    return f"<td>{checker_link(c)}{unstable_note(c)}</td>"


def measured_versions(c: Checker, data: dict) -> dict[str, tuple[str, list[str]]]:
    """Group published tracks by the revision they actually measured, not today's pin, newest first."""
    versions: dict[str, tuple[str, list[str]]] = {}
    dates: dict[str, str] = {}

    def add(track: str, d: dict) -> None:
        if revision := d.get("revision"):
            version, tracks = versions.get(revision, ("", []))
            versions[revision] = (d.get("version") or version or c.release_version(revision), tracks + [track])
            dates[revision] = max(dates.get(revision, ""), d.get("date", ""))

    for track, label in (
        ("conformance", "PBT"),
        ("gbt", "GBT"),
        ("mt", "MT"),
        ("coverage", "Feature coverage"),
        ("examples", "Real specs"),
        ("multiworker", "Multiworker"),
        ("repeatability", "Repeatability"),
        ("scaling", "Scaling"),
        ("timing", "Timing"),
    ):
        if (d := data[track].get(c.id)) and (track != "timing" or "rounds" in d):
            add(label, d)
    if c.id == "tlc":
        references: dict[str, str] = {}
        for d in data["conformance"].values():
            references[d.get("tlc")] = max(references.get(d.get("tlc"), ""), d.get("date", ""))
        for revision, date in references.items():
            add("PBT reference", {"revision": revision, "date": date})
    for track, label in (("corpus", "Corpus"), ("corpus_timing", "Corpus timing"), ("timing_own", "Timing beside TLC")):
        for group, results in data[track].items():
            if d := results.get(c.id):
                add(f"{label}: {group}", d)
    # Newest first, and by revision among those of one date.
    return {revision: versions[revision] for revision in sorted(sorted(versions), key=dates.__getitem__, reverse=True)}


def version_label(c: Checker, revision: str, version: str = "") -> str:
    commit = re.fullmatch(r"[0-9a-fA-F]{7,40}", revision)
    code = f"<code>{e(revision[:7] if version and commit else revision)}</code>"
    if commit:
        code = f'<a href="{e(c.repo)}/commit/{e(revision)}">{code}</a>'
    return f"{e(version)} ({code})" if version else code


def revision_label(c: Checker, d: dict) -> str:
    return version_label(c, d["revision"], d.get("version") or c.release_version(d["revision"]))


def version_cell(c: Checker, data: dict) -> str:
    versions = measured_versions(c, data)
    if not versions:
        return td("—", "", "wrap")
    if len(versions) > 1:
        return td(f'<a href="{{ROOT}}checkers/{c.id}/index.html#versions">Mixed ({len(versions)})</a>', "", "wrap")
    revision, (version, _) = next(iter(versions.items()))
    return td(version_label(c, revision, version), None, "wrap")


def versions_of(c: Checker, data: dict) -> str:
    versions = measured_versions(c, data)
    if not versions:
        return '<h2 id="versions">Measured versions</h2><p>No recorded revision yet.</p>'
    rows = [
        td(version_label(c, revision, version), None, "wrap") + td(e(", ".join(tracks)), None, "wrap")
        for revision, (version, tracks) in versions.items()
    ]
    return (
        '<h2 id="versions">Measured versions</h2>'
        "<p>Revisions of the published results, with release versions when known. Tracks can be measured at different revisions.</p>"
        + table(["Version / commit", "Tracks"], rows, text=2)
    )


def model_name(path: str) -> str:
    spec = e(path.rsplit("/", 1)[0])
    return f'<a href="https://github.com/tlaplus/Examples/tree/master/specifications/{spec}">{e(path).replace("/", "/<wbr>")}</a>'


def run_link(id: str, r: dict, text: str) -> str:
    """A run on the checker's page, where its output is."""
    return f'<a href="{{ROOT}}checkers/{id}/index.html#run-{e(r["model"])}">{text}</a>'


def ci_link(d: dict) -> str:
    """The CI run a result file came from; older files and local runs name none."""
    return f' (<a href="{e(d["run"])}">CI run</a>)' if d.get("run") else ""


def parts(g: dict[str, int]) -> dict[str, int]:
    return {f"g-{k}": n for k, n in g.items()}


def judgment_parts(judgments: dict[str, int]) -> dict[str, int]:
    return {f"j-{i}": judgments[j] for i, j in enumerate(JUDGMENTS)}


# ---------------------------------------------------------------------------
# Pages


def scores(c: Checker, data: dict) -> dict:
    """A checker's own numbers, None where it was not measured."""
    conf, ex = data["conformance"], data["examples"]
    out: dict = dict.fromkeys(
        (
            "agree",
            "place",
            "violations",
            "unsound",
            "unsound_share",
            "failed",
            "disputed",
            "unresolved_count",
            "defects",
            "unresolved",
            "solved",
            "total",
            "cpu",
            "cpu_range",
            "cpu_place",
            "rss_mb",
        )
    )
    if c.id == "tlc" and (t := report.tlc_conformance(conf)):
        out.update(defects=t["per_1k"])
    elif c.id in conf:
        s = report.conformance(conf[c.id])
        out.update(
            agree=s["share"]["agree"],
            failed=s["groups"]["failed"],
            disputed=s["groups"]["disputed"],
            unresolved_count=s["judgments"]["unresolved"],
            defects=s["per_1k"]["checker defect"],
            unresolved=s["per_1k"]["unresolved"],
        )
    if r := report.ranking(data).get(c.id):
        out.update(place=r["place"], violations=r["violations"], unsound=r["failed"], unsound_share=r["failed_share"])
    if c.id in ex:
        s, perf = report.examples(ex[c.id]), report.performance(data["timing"])[1]
        p, place = perf[c.id], report.ranks(perf, "cpu_range").get(c.id)
        out.update(solved=s["solved"], total=s["total"], rss_mb=p["rss_mb"])
        out.update(cpu=p["cpu_seconds"], cpu_range=p["cpu_range"], cpu_place=place)
    return out


def number(x: float | None, fmt: str) -> str:
    return td("—", "") if x is None else td(format(x, fmt), x)


def temporal_section(checkers: dict[str, Checker], data: dict) -> str:
    """Each checker on the feature specs and real specs that check a temporal property."""
    features = {f.id for f in load_features() if has_property(FEATURES_DIR / f.config)}
    found = []
    for id, c in checkers.items():
        sides = [
            report.temporal(data[track][id]["runs"], key, chosen) if id in data[track] else None
            for track, key, chosen in (("coverage", "feature", features), ("examples", "model", data["temporal"]))
        ]
        if any(sides):
            wrong, failed, traces = (sum(s[k] for s in sides if s) for k in ("disputed", "failed", "bad trace"))
            unsupported = sum(s["unsupported"] for s in sides if s)
            found.append((wrong, failed + unsupported, order.name(c.name), c, sides, traces))
    if not found:
        return ""
    rows = [
        name_cell(c)
        + "".join(td(f"{s['agree']}/{s['total']}", s["agree"] / s["total"]) if s else td("—", "") for s in sides)
        + td(wrong, wrong)
        + td(traces, traces)
        + td(missing, missing)
        for wrong, missing, _, c, sides, traces in sorted(found, key=lambda row: row[:3])
    ]
    head = ["Checker", "Feature specs", "Real specs", "Disputed", "of which bad trace", "Unsupported + failed"]
    return (
        '<h2 id="temporal">Temporal properties</h2>'
        "<p>The specs and models whose configuration lists a <code>PROPERTY</code>: liveness, fairness and action "
        "properties. A count is of those the checker ran, matching the recorded verdict, names and state count. "
        f"{BAD_TRACE_NOTE}</p>" + table(head, rows)
    )


def overview(checkers: dict[str, Checker], data: dict) -> str:
    measured, pending = [], []
    for c in checkers.values():
        if c.id in data["conformance"] or c.id in data["examples"] or c.run:
            measured.append((c, scores(c, data)))
        else:
            f = report.findings(data["findings"], c.findings)
            pending.append(
                name_cell(c)
                + td(e(c.language), None, "")
                + f'<td><a href="{e(c.repo)}">{e(c.repo.removeprefix("https://github.com/"))}</a></td>'
                + td(f["open"], f["open"])
            )
    rows = []
    for c, m in measured:
        f = report.findings(data["findings"], c.findings)
        if c.id == "tlc" and data["conformance"]:
            agree = td("100.0%<sup>*</sup>", 1.0)
            violations = unsound = td("0<sup>*</sup>", 0)
            disputed = td("0<sup>*</sup>", 0)
        else:
            agree = td("—", "") if m["agree"] is None else td(pct(m["agree"]), m["agree"])
            violations = number(m["violations"], ",d")
            if m["unsound"] is None:
                unsound = td("—", "")
            elif m["unsound"]:
                unsound = td(f"{m['unsound']:,} ({100 * m['unsound_share']:.2f}%)", m["unsound_share"])
            else:
                unsound = td("0", 0)
            if m["disputed"] is None:
                disputed = td("—", "")
            elif m["unresolved_count"]:
                disputed = td(f"{m['disputed']:,} ({m['unresolved_count']:,} unr.)", m["disputed"])
            else:
                disputed = td(f"{m['disputed']:,}", m["disputed"])
        solved = td("—", "") if m["total"] is None else td(f"{m['solved']}/{m['total']}", m["solved"] / (m["total"] or 1))
        rows.append(
            name_cell(c)
            + version_cell(c, data)
            + td(m["place"] or "—", (m["place"] or "").rstrip("="))
            + violations
            + unsound
            + agree
            + disputed
            + number(m["defects"], ".2f")
            + td(f["open"], f["open"])
            + solved
            + ranged(m["cpu"], m["cpu_range"], ".1f", place=m["cpu_place"])
            + number(m["rss_mb"], ".0f")
        )
    head = [
        "Checker",
        "Version / commit",
        "Rank",
        "Disagrees with TLC: missed / false violation",
        "Unsupported + failed",
        "Agree (PBT)",
        "Disputed (PBT)",
        "Defects / 1k",
        "Open findings",
        "Real specs",
        "CPU time (s)",
        "Memory (MB)",
    ]
    shown = [(c.name, m) for c, m in measured]
    charts_html = ""
    if data["conformance"]:
        charts_html += charts.figure(
            "Conformance outcomes per checker (FuzzTLA PBT)",
            charts.segmented(
                [(checkers[id].name, parts(report.conformance(c)["groups"])) for id, c in data["conformance"].items()],
                GROUP_NAMES,
                "Conformance outcomes",
            ),
            "Share of compared modules (including each checker's own failures and unsupported inputs; excluding TLC "
            'crashes and timeouts). The number is the share that agree; see <a href="{ROOT}conformance/index.html">'
            "Conformance</a> for outcome counts and disputes.",
            charts.legend(GROUP_NAMES),
        )
        charts_html += charts.figure(
            "Conformance failures per checker (FuzzTLA PBT)",
            charts.bars(
                [(n, float(m["failed"]), f"{m['failed']:,}") for n, m in shown if m["failed"] is not None],
                "Conformance failures",
                cls="g-failed",
            ),
            "Generated modules where the checker crashed, timed out, ran out of memory, or exited with an unconfirmed "
            "error. Lower is better.",
        )
        if any((m["defects"] or 0) > 0 for _, m in shown):
            charts_html += charts.figure(
                "Confirmed defects per 1,000 generated modules",
                charts.bars(
                    [(n, m["defects"], "—" if m["defects"] is None else f"{m['defects']:.2f}") for n, m in shown],
                    "Defects",
                    cls="g-disputed",
                ),
                "Disputes settled against the checker by a FuzzTLA finding. Lower is better.",
            )
    if data["examples"]:
        example_names = {"g-agree": "recorded result", "g-unsupported": "did not match"}
        charts_html += charts.figure(
            "tlaplus/Examples models that reach the recorded result",
            charts.segmented(
                [
                    (n, {"g-agree": int(m["solved"]), "g-unsupported": int(m["total"] - m["solved"])})
                    for n, m in shown
                    if m["total"]
                ],
                example_names,
                "Recorded results",
            ),
            "Share of models reaching the recorded result. Higher is better.",
            charts.legend(example_names),
        ) + cpu_time_figure(checkers, data["timing"])
    tlc_excluded = max(
        (c.get("excluded", {}).get("TLC crashed or timed out", 0) for c in data["conformance"].values()), default=0
    )
    tlc_note = (
        '<p class="muted"><sup>*</sup> TLC is pinned at the top as the differential baseline of PBT: by construction '
        "it agrees with itself on 100.0% of compared modules (0 violations, failures, and disputes); modules where TLC crashed or timed "
        f"out{f' ({tlc_excluded:,} in this campaign)' if tlc_excluded else ''} are excluded from the compared set and "
        'reported on <a href="{ROOT}conformance/index.html">Conformance</a>. Its Defects / 1k counts only disputes '
        "settled against TLC across all campaigns (not other checkers' unresolved disputes).</p>"
        if data["conformance"]
        else ""
    )
    body = (
        f'<p class="lead">{e(theme.TAGLINE)}</p>'
        '<p class="muted"><a href="#how-scoring-works">How scoring works</a></p>'
        + SEEDS_NOTE
        + table(head, rows, text=2)
        + "<p>Version / commit identifies the measured revision; mixed revisions link to the checker’s track details.</p>"
        + tlc_note
        + skipped_note(data)
        + temporal_section(checkers, data)
        + f'<p class="muted">{stamps(data)} Rows are in rank order, unranked checkers last; click a column to sort by it.'
        ' See <a href="{ROOT}conformance/index.html">Conformance</a> '
        'for outcome breakdowns and <a href="{ROOT}methodology/index.html">Methodology</a> for how each track is measured.</p>'
        + charts_html
        + '<h2 id="how-scoring-works">How scoring works</h2>'
        f"<p><b>Disclosure.</b> {e(DISCLOSURE)}</p>"
        "<ul>"
        "<li><b>Rank</b>: by fewer missed and false violations first, then a smaller share of unsupported and failed "
        "modules, then higher Agree (PBT), then fewer Disputed (PBT); checkers equal on all four share a place (1=). "
        f"{unranked_note(checkers, data)}</li>"
        "<li><b>Disagrees with TLC: missed / false violation</b>: PBT and GBT modules where the checker passes and TLC "
        "finds a violation, or the checker finds one and TLC passes. GBT also counts a disagreement with the graph's "
        "known answer. This is provisional evidence, not a settled defect. A finding settles a dispute, and one that "
        "rules against TLC takes it off the checker's count at the next measurement.</li>"
        "<li><b>Unsupported + failed</b>: compared PBT and GBT modules the checker cannot parse or declines, crashes on, times out "
        "or runs out of memory on, or fails with an unconfirmed error.</li>"
        "<li><b>Agree (PBT)</b>: share of compared FuzzTLA generated modules with TLC's verdict, kind of violation "
        "or error, and distinct-state count (excluding modules where TLC crashed or timed out).</li>"
        "<li><b>Disputed (PBT)</b>: compared modules with a different verdict, kind of violation or error, or state "
        "count (<code>unr.</code> counts disputes no finding or conformance note has settled yet).</li>"
        "<li><b>Defects / 1k</b>: disputes in this campaign already settled against the checker by a "
        '<a href="{ROOT}findings/index.html">finding</a>, per 1,000 compared modules. A <code>0.00</code> rate does not '
        "mean zero bugs: crashes, unresolved disputes, and findings outside this campaign are reported separately.</li>"
        "<li><b>Open findings</b>: open defects filed against the checker in FuzzTLA. Findings accumulate over "
        "FuzzTLA's history, so checkers fuzzed longer (such as TLC and Apalache) have more filed findings than recently "
        "added checkers.</li>"
        "<li><b>Real specs</b>: tlaplus/Examples models on which it reaches the result Examples records.</li>"
        "<li><b>CPU time</b> and <b>Memory</b>: total CPU time and median peak memory on the Examples models every timed "
        f"checker solves (a checker solving fewer than {report.TIMED_SHARE:.0%} is not timed with the others: see the Report page). Under a CPU time are the "
        "checker's place and the range over the timing rounds; checkers whose ranges overlap share a place (2=). "
        "Fast time on Examples "
        "does not imply robustness on random inputs.</li></ul>"
    )
    if pending:
        body += (
            '<h2 id="not-measured">Not measured yet</h2><p>These checkers have no build recipe in FuzzTLA yet. '
            'Adding one is how a checker joins (see <a href="{ROOT}methodology/index.html#joining">Methodology</a>).</p>'
            + table(["Checker", "Language", "Repository", "Open findings"], pending, text=3)
        )
    return body


def unranked_note(checkers: dict[str, Checker], data: dict) -> str:
    """Who has no place, and why."""
    reasons = []
    for id, r in report.ranking(data).items():
        if r["place"] is None:
            c = checkers[id]
            why = (
                "it exits 1 for every failure, which GBT cannot run, so it has no GBT result"
                if c.nonzero
                else "it lacks a PBT or GBT result on the same modules as the others"
            )
            reasons.append(f"{e(c.name)}, because {why}")
    note = "Not ranked: TLC, because it is the reference of PBT"
    return "; ".join([note, *sorted(reasons)]) + "."


def stamps(data: dict) -> str:
    dates = sorted(
        {
            d["date"]
            for track in ("conformance", "gbt", "mt", "coverage", "examples", "multiworker", "repeatability", "scaling", "timing")
            for d in data.get(track, {}).values()
        }
    )
    if not dates:
        return "No results yet."
    span = dates[0] if len(dates) == 1 else f"{dates[0]} to {dates[-1]}"
    return f"Measured {span}; findings at FuzzTLA <code>{e(data['findings']['fuzztla'])}</code>."


def outcome_definitions() -> str:
    return (
        '<h2 id="outcomes">Outcomes</h2><ul>'
        "<li><b>Agree</b>: the same verdict; for two passes, the same number of distinct states. A checker that declines input TLC "
        "rejects, with an error or a refusal, agrees.</li>"
        "<li><b>Unsupported</b>: the checker cannot parse a spec TLC parses (exit status 150 or 151), or declines one TLC gives a verdict on "
        "(WarpSpec's exit status 1 with <code>interpreter declined</code>).</li>"
        "<li><b>Crash</b>, <b>timeout</b> and <b>out of memory</b>: the checker died, ran out of time, or held "
        "more memory than each run is allowed.</li>"
        "<li><b>Unconfirmed</b>: a checker that exits 1 for every failure did so where the other side finds a violation.</li>"
        "<li><b>Missed violation</b>: the checker passes where the other side finds a violation.</li>"
        "<li><b>False violation</b>: the checker finds a violation where the other side passes.</li>"
        "<li><b>Error disputed</b>: one side reports an error, such as an evaluation error, and the other does not.</li>"
        "<li><b>Kind differs</b>: both find a violation or both reject the spec, but of different kinds, such as an "
        "invariant against a liveness property, or a parse error against an evaluation error. Exit statuses 75 and 255 "
        "are one kind, an evaluation error.</li>"
        "<li><b>State count</b>: both pass, with different numbers of distinct states.</li></ul>"
        "<p>A dispute does not say which side is wrong; that takes a judgment against TLA⁺'s semantics.</p>"
    )


# FuzzTLA runs the campaigns, so no trace of theirs is judged.
CAMPAIGN_OUTCOMES = tuple(o for o in OUTCOMES if o != "bad trace")


def corpus_section(checkers: dict[str, Checker], conf: dict[str, dict]) -> str:
    """Construct diversity of the generated corpus and each checker's unsupported counts per construct."""
    with_corpus = {id: c["corpus"] for id, c in conf.items() if c.get("corpus", {}).get("constructs")}
    if not with_corpus:
        return ""
    totals: dict[str, int] = {}
    for info in with_corpus.values():
        for name, count in info["constructs"].items():
            totals[name] = max(totals.get(name, 0), count)
    ids = list(with_corpus)
    rows = []
    for name, total in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0])):
        cells = []
        for id in ids:
            n = with_corpus[id].get("unsupported", {}).get(name, 0)
            cells.append(td(f"{n:,}" if n else "0", n))
        rows.append(td(f"<code>{e(name)}</code>", None, "") + td(f"{total:,}", total) + "".join(cells))
    return (
        '<h2 id="corpus">Corpus coverage</h2>'
        "<p>TLA⁺ constructs present in the generated corpus, and how many modules using each construct each "
        "checker reported as unsupported (parse error).</p>"
        + table(["Construct", "Modules", *(checker_link(checkers[id]) for id in ids)], rows)
    )


def seed_text(conf: dict[str, dict]) -> str:
    """The seed of the campaigns, or all of them when a checker kept an older run's results."""
    seeds = sorted({c["seed"] for c in conf.values()})
    return f"seed{'s' if len(seeds) > 1 else ''} {', '.join(f'<code>{s}</code>' for s in seeds)}"


def excluded_section(checkers: dict[str, Checker], conf: dict[str, dict]) -> str:
    """What each checker gave on the modules left out of PBT because TLC gave no verdict: information only."""
    found = [(id, tlc, gave) for id, c in conf.items() for tlc, gave in sorted(c.get("excluded_verdicts", {}).items())]
    if not found:
        return ""
    verdicts = [v for v in VERDICTS if any(v in gave for _, _, gave in found)]
    rows = [
        name_cell(checkers[id]) + td(e(tlc), None, "") + "".join(td(gave.get(v, 0), gave.get(v, 0)) for v in verdicts)
        for id, tlc, gave in found
    ]
    return (
        '<h2 id="excluded">Modules left out because TLC gave no verdict</h2>'
        "<p>PBT compares a checker with TLC, so it drops the modules where TLC itself crashes, runs out of memory or times out. This is "
        "what each checker gave on them. It is information, not a score: there is nothing here to compare with, and "
        "no share, rate or ranking counts these modules.</p>"
        + table(["Checker", "TLC", *(v.capitalize() for v in verdicts)], rows, text=2)
    )


def unrun_rows(
    checkers: dict[str, Checker], ran: dict[str, dict], columns: int, *, track: str, version: bool = False
) -> list[str]:
    """A row for each checker without a campaign, saying why in its first cell."""

    def why(c: Checker) -> str:
        if track == "conformance" and c.id == "tlc":
            return "TLC is the other side"
        if track == "gbt" and c.nonzero:
            return "Not run: its exit statuses are not TLC's"
        return "No FuzzTLA run yet" if c.preset or c.id == "tlc" else "No FuzzTLA preset"

    return [
        name_cell(c) + (td("—", "", "wrap") if version else "") + td(why(c), "", "") + td("—", "") * (columns - 1)
        for id, c in checkers.items()
        if id not in ran
    ]


def campaign_block(checkers: dict[str, Checker], conf: dict[str, dict], *, label: str, track: str) -> str:
    # Match the outcome chart: highest agreement share first, then checker name.
    conf = dict(
        sorted(
            conf.items(), key=lambda item: (-report.conformance(item[1])["share"]["agree"], order.name(checkers[item[0]].name))
        )
    )
    rows = []
    for id, c in conf.items():
        s = report.conformance(c)
        checker = checkers[id]
        revision = c.get("revision", "")
        version = c.get("version") or checker.release_version(revision)
        rows.append(
            name_cell(checker)
            + td(version_label(checker, revision, version) if revision else "—", None, "wrap")
            + td(c["seed"], c["seed"])
            + td(f"{s['total']:,}", s["total"])
            + td(f"{s['excluded']:,}", s["excluded"])
            + td(f"{s['compared']:,}", s["compared"])
            # A result measured before an outcome existed says nothing about it.
            + "".join(number(c["counts"].get(o), "d") for o in CAMPAIGN_OUTCOMES)
        )
    return (
        charts.figure(
            label,
            charts.segmented(
                [(checkers[id].name, parts(report.conformance(c)["groups"])) for id, c in conf.items()],
                GROUP_NAMES,
                label,
            ),
            "Share of compared modules (including the checker's own failures and unsupported inputs); the number is the share that agree.",
            charts.legend(GROUP_NAMES),
        )
        + table(
            [
                "Checker",
                "Version / commit",
                "Seed",
                "Total",
                "Excluded",
                "Compared",
                *(o.capitalize() for o in CAMPAIGN_OUTCOMES),
            ],
            rows + unrun_rows(checkers, conf, 4 + len(CAMPAIGN_OUTCOMES), track=track, version=True),
            text=2,
        )
        + kind_section(checkers, conf)
    )


# TLC's exit statuses, which a compatible checker gives for the same events.
STATUS_NAMES = {
    10: "assumption violated",
    11: "deadlock",
    12: "safety violated",
    13: "liveness violated",
    14: "assertion violated",
    75: "spec evaluation failed",
    76: "safety evaluation failed",
    77: "liveness evaluation failed",
    150: "spec parse error",
    151: "config parse error",
    255: "general error",
}
TOP_PAIRS = 3


BAD_TRACE_NOTE = (
    "Bad trace: a liveness counterexample that TLC rejects. Only a lasso printed in TLC's form, under a "
    "configuration without VIEW, SYMMETRY or ALIAS, is judged, so none says nothing about the other counterexamples."
)


def kind_side(verdict: str, status: int | None) -> str:
    if status is None:
        return f"{verdict}, status unknown"
    name = STATUS_NAMES.get(status)
    return f"{verdict}, exit {status}" + (f" ({name})" if name else "")


def pair_table(checkers: dict[str, Checker], conf: dict[str, dict], key: str, lead: str) -> str:
    rows = []
    for id, c in conf.items():
        # Results measured before the pairs were kept have none.
        pairs = c.get(key, [])
        total = sum(n for *_, n in pairs)
        for tlc, tlc_status, got, got_status, n in pairs[:TOP_PAIRS]:
            rows.append(
                name_cell(checkers[id])
                + td(e(kind_side(tlc, tlc_status)), None, "")
                + td(e(kind_side(got, got_status)), None, "")
                + td(f"{n:,} of {total:,}", n)
            )
    return f"<p>{lead}</p>" + table(["Checker", "TLC", "Checker's result", "Modules"], rows, text=3) if rows else ""


def kind_section(checkers: dict[str, Checker], conf: dict[str, dict]) -> str:
    """The most frequent exit status pairs, of kind differences and of agreements on different statuses."""
    pairs_html = pair_table(
        checkers,
        conf,
        "kind_pairs",
        f"Kind differs, by exit status: each checker's {TOP_PAIRS} most frequent pairs. "
        "A pair with one status on both sides differs in the name of what is broken.",
    ) + pair_table(
        checkers,
        conf,
        "same_pairs",
        "Counted as agreeing although the exit statuses differ, for information: 75 and 255 are both an evaluation "
        "error, 150 and 151 count as one only where both tools report the same constant <code>FALSE</code> invariant, "
        "and a decline (status 1) agrees with any rejection.",
    )
    counts = [f"{e(checkers[id].name)} {c['unknown_kinds']:,}" for id, c in conf.items() if c.get("unknown_kinds")]
    unknown = (
        f"<p>Modules where a rerun did not give the recorded verdict, so their kinds could not be compared: "
        f"{', '.join(counts)}.</p>"
        if counts
        else ""
    )
    return pairs_html + unknown


def corpus_badge(conf: dict[str, dict]) -> str:
    ids = sorted({c["corpus_id"] for c in conf.values() if c.get("corpus_id")})
    if not ids:
        return ""
    if len(ids) == 1:
        return f", shared corpus <code>{e(ids[0])}</code>"
    return f", corpora {', '.join(f'<code>{e(i)}</code>' for i in ids)} (not identical across checkers)"


def oracle_section(checkers: dict[str, Checker], conf: dict[str, dict], *, id: str, title: str, lead: str) -> str:
    setup = next(iter(conf.values()), None)
    if not setup:
        return ""
    return (
        f'<h2 id="{id}">{e(title)}</h2>'
        f"<p>{lead} Each campaign has {setup['entries']:,} modules, {seed_text(conf)}, "
        f"FuzzTLA <code>{e(setup['fuzztla'])}</code>{corpus_badge(conf)}; each check is killed after {setup['timeout']} s.</p>"
        + campaign_block(checkers, conf, label=f"{title}: outcomes per checker", track=id)
    )


def conformance_page(checkers: dict[str, Checker], data: dict) -> str:
    conf, gbt, mt = data["conformance"], data.get("gbt", {}), data.get("mt", {})
    setup = next(iter(conf.values()), None)
    if not (setup or gbt or mt):
        return "<p>No campaign has run yet.</p>"
    judged = []
    for id, c in conf.items():
        s = report.conformance(c)
        disputes = sum(s["judgments"].values())
        judged.append(
            name_cell(checkers[id])
            + td(disputes, disputes)
            + "".join(td(s["judgments"][j], s["judgments"][j]) for j in JUDGMENTS)
        )
    pbt_html = (
        (
            '<h2 id="pbt">Differential conformance (PBT)</h2>'
            f"<p>Each campaign has {setup['entries']:,} modules, {seed_text(conf)}, FuzzTLA "
            f"<code>{e(setup['fuzztla'])}</code> and TLC <code>{e(setup['tlc'])}</code>{corpus_badge(conf)}; each check is killed after "
            f"{setup['timeout']} s. Modules where TLC crashes or times out, or that were not checked by both, "
            "are reported apart as excluded and left out of the agreement share.</p>"
            + campaign_block(checkers, conf, label="PBT: outcomes per checker", track="conformance")
            + '<h2 id="disputes">How disputes were settled</h2>'
            "<p>FuzzTLA's triager names, for each dispute, the document that explains it:</p><ul>"
            "<li><b>Checker defect</b>: a finding filed against the checker.</li>"
            "<li><b>TLC defect</b>: a finding filed against TLC; the checker is right.</li>"
            "<li><b>Documented difference</b>: a conformance document, where TLA⁺ leaves the result open or the tools "
            "knowingly differ.</li>"
            "<li><b>Unresolved</b>: no document yet. Someone has to judge it against TLA⁺'s semantics.</li></ul>"
            + charts.figure(
                "Disputes, by how they were settled",
                charts.counts(
                    [(checkers[id].name, judgment_parts(c["judgments"])) for id, c in conf.items()], JUDGMENT_NAMES, "Disputes"
                ),
                key=charts.legend(JUDGMENT_NAMES),
            )
            + table(
                ["Checker", "Disputes", *(j.capitalize() for j in JUDGMENTS)],
                judged + unrun_rows(checkers, conf, 1 + len(JUDGMENTS), track="conformance"),
            )
            + excluded_section(checkers, conf)
            + corpus_section(checkers, conf)
        )
        if setup
        else ""
    )
    ungraphed = [e(c.name) for c in checkers.values() if c.nonzero]
    gbt_html = oracle_section(
        checkers,
        gbt,
        id="gbt",
        title="Graph-based testing (GBT)",
        lead="Checks each checker against expected outcomes computed from FuzzTLA's generated state graphs. The oracle accepts "
        "an evaluation error, so TLC checks the same modules, and where the oracle fails or cannot judge, the two are compared."
        + (
            f" Not run for {', '.join(ungraphed)}: a checker that exits 1 for every failure cannot report a counterexample."
            if ungraphed
            else ""
        ),
    )
    mt_html = oracle_section(
        checkers,
        mt,
        id="mt",
        title="Metamorphic testing (MT), a self-consistency check",
        lead="Checks whether each checker gives the same result for a module and a rewrite of it that TLA⁺ proves equivalent. "
        "This compares a checker with itself: one that is consistently wrong passes, so MT does not count in the rank. "
        "Only the kind of a violation or rejection is compared with TLC's here.",
    )
    return (
        '<p class="lead">FuzzTLA evaluates every checker with differential property-based testing (PBT), '
        "graph-based ground-truth testing (GBT), and metamorphic testing (MT), reported separately. In all three, "
        "where TLC and a checker both find a violation or both reject a module, both run again from the command line "
        "and their exit statuses are compared.</p>" + pbt_html + gbt_html + mt_html + outcome_definitions()
    )


def skipped_note(data: dict) -> str:
    """The Examples models left out for every checker, each with its reason."""
    tlc = data["examples"].get("tlc", {}).get("revision")
    items = "".join(
        f"<li><code>{e(path.removeprefix('specifications/').removesuffix('.cfg'))}</code>: {e(reason)}</li>"
        for source in corpus.load(corpus.EXAMPLES)
        for path, reason in sorted(source.excluded.items())
    )
    at = f" TLC here is at <code>{e(tlc)}</code>." if tlc else ""
    return f'<p class="muted">Left out of the real-specs track for every checker:{at}</p><ul class="muted">{items}</ul>'


def examples_matrix(checkers: dict[str, Checker], data: dict, cell) -> str:
    ids = list(data["examples"])
    by_model: dict[str, dict[str, dict]] = {}
    expected: dict[str, list] = {}
    for id in ids:
        expected.update(data["examples"][id]["expected"])
        for r in data["examples"][id]["runs"]:
            by_model.setdefault(r["model"], {})[id] = r
    rows = []
    for model, results in sorted(by_model.items()):
        want, states = expected.get(model, ["", None])
        rows.append(
            td(model_name(model), None, "wrap")
            + td(want, None, "")
            + td(f"{states:,}" if states else "—", states or "")
            + "".join(cell(id, results[id]) if id in results else td("—", "") for id in ids)
        )
    return table(["Model", "Recorded", "States", *(checker_link(checkers[id]) for id in ids)], rows, text=2)


def outcome_label(outcome: str) -> str:
    cls = "agree" if outcome == "agree" else "non-agree"
    return f'<span class="{cls}">{e(outcome)}</span>'


def feature_cell(r: dict | None) -> str:
    """A targeted feature spec's outcome."""
    if not r:
        return td("—", "")
    return td(outcome_label(r["outcome"]))


def coverage_page(checkers: dict[str, Checker], data: dict) -> str:
    cov, ex, conf = data.get("coverage", {}), data["examples"], data["conformance"]
    ids = [id for id in checkers if id in cov or id in ex or id in conf]
    if not ids:
        return "<p>No coverage run yet.</p>"
    summary_rows, feature_bars = [], []
    for id in ids:
        c_cov = report.coverage(cov[id]) if id in cov else None
        c_ex = report.examples(ex[id]) if id in ex else None
        c_conf = report.conformance(conf[id]) if id in conf else None
        feat_cell = (
            td("—", "") if not c_cov else td(f"{c_cov['supported']}/{c_cov['total']}", c_cov["supported"] / (c_cov["total"] or 1))
        )
        prac_cell = (
            td("—", "")
            if not c_ex
            else td(
                f"{c_ex['solved']}/{c_ex['total']} ({pct(c_ex['solved'] / (c_ex['total'] or 1))})",
                c_ex["solved"] / (c_ex["total"] or 1),
            )
        )
        unsup_cell = td("—", "") if not c_conf else td(pct(c_conf["share"]["unsupported"]), c_conf["share"]["unsupported"])
        summary_rows.append(name_cell(checkers[id]) + feat_cell + prac_cell + unsup_cell)
        if c_cov:
            feature_bars.append(
                (checkers[id].name, c_cov["supported"] / (c_cov["total"] or 1), f"{c_cov['supported']} of {c_cov['total']}")
            )

    matrix_html = ""
    if cov:
        cov_ids = list(cov)
        by_feature: dict[str, dict[str, dict]] = {}
        meta: dict[str, dict] = {}
        for id in cov_ids:
            for f in cov[id]["features"]:
                meta.setdefault(f["id"], f)
            for r in cov[id]["runs"]:
                by_feature.setdefault(r["feature"], {})[id] = r
        m_rows = []
        for fid, f in meta.items():
            cells = [feature_cell(by_feature.get(fid, {}).get(id)) for id in cov_ids]
            m_rows.append(td(e(f["category"]), None, "") + td(e(f["name"]), None, "wrap") + "".join(cells))
        matrix_html = (
            '<h2 id="features">Feature coverage matrix</h2>'
            "<p>Targeted specs covering language constructs, standard modules, temporal properties, and configuration options.</p>"
            + table(["Category", "Feature", *(checker_link(checkers[id]) for id in cov_ids)], m_rows, text=2)
        )

    chart_html = (
        charts.figure(
            "Targeted feature coverage",
            charts.bars(feature_bars, "Feature coverage", higher=True),
            "Targeted TLA⁺ fragment specs reaching the expected verdict and state count. Higher is better.",
        )
        if feature_bars
        else ""
    )
    return (
        '<p class="lead">How much of TLC\'s supported TLA⁺ fragment each checker covers: targeted feature tests, '
        "practical tlaplus/Examples specs, and unsupported rate on generated modules.</p>"
        + f"<p>{BAD_TRACE_NOTE}</p>"
        + chart_html
        + table(["Checker", "Feature tests", "Practical specs", "Conformance unsupported"], summary_rows)
        + matrix_html
    )


def cut_short(s: dict) -> str:
    """Says how far a run got whose job's time ran out, or nothing for a whole one."""
    if not s["unrun"]:
        return ""
    return f" Timed out at {s['total']} of {s['total'] + s['unrun']} models: the rest were not run and are not counted."


def real_specs_page(checkers: dict[str, Checker], data: dict) -> str:
    ex = data["examples"]
    first = next(iter(ex.values()), None)
    if not first:
        return "<p>No run yet.</p>"
    rows = []
    for id, d in ex.items():
        s = report.examples(d)
        rows.append(
            name_cell(checkers[id]) + td(s["total"], s["total"]) + "".join(td(s["counts"][o], s["counts"][o]) for o in OUTCOMES)
        )

    def cell(id: str, r: dict) -> str:
        outcome = report.normalize_outcome(r["outcome"], ex[id]["expected"].get(r["model"], [""])[0])
        if outcome == "agree":
            return td("agree")
        text = f'<span class="bad">{e(outcome)}</span>' if outcome in GROUPS["disputed"] else e(outcome)
        return td(run_link(id, r, text))

    mw = data.get("multiworker", {})
    mw_html = ""
    if mw:
        mw_rows = []
        ran = {r["model"] for d in mw.values() for r in d["runs"]}
        left = {model: why for model, why in data["one_worker"].items() if model in ran}
        for id, d in mw.items():
            p = report.multiworker_parity(ex.get(id), d, left)
            parity = td(f"{p['matched']}/{p['compared']}", p["matched"] / (p["compared"] or 1)) if p["compared"] else td("—", "")
            mw_rows.append(
                name_cell(checkers[id])
                + td(p["workers"], p["workers"])
                + td(f"{p['solved']}/{p['total']}", p["solved"])
                + parity
                + td(p["outcome_diff"], p["outcome_diff"])
                + td(p["state_diff"], p["state_diff"])
            )
        single_only = [checkers[id].name for id in ex if not any("{workers}" in a for a in checkers[id].run) and id not in mw]
        note = (
            f" {e(', '.join(single_only))} {'has' if len(single_only) == 1 else 'have'} no multi-worker option."
            if single_only
            else ""
        )
        mw_html = (
            '<h2 id="multiworker">Multi-worker correctness</h2>'
            f"<p>Each checker that supports multiple workers re-runs the same models with more than one worker, "
            f"checked against both the manifest and its own single-worker run.{note}</p>"
            + one_worker_note(left)
            + table(["Checker", "Workers", "Recorded results", "1w parity", "Outcome diffs", "State diffs"], mw_rows)
        )

    return (
        '<p class="lead">The specs people write: the models of tlaplus/Examples, each compared with the result '
        "its manifest records.</p>"
        "<p>The recorded result is what the spec's authors and Examples' CI expect: the verdict, and the number "
        "of distinct states when the manifest has it. A difference from it is a dispute.</p>"
        f"<p>tlaplus/Examples at <code>{e(first['examples'])}</code>: every exhaustive-search model recorded to finish "
        f"in {e(first['max_runtime'])} or less. Each run has one worker and {first['timeout']:.0f} s.</p>"
        + charts.figure(
            "Outcomes per checker",
            charts.segmented(
                [(checkers[id].name, parts(report.examples(d)["groups"])) for id, d in ex.items()], GROUP_NAMES, "Outcomes"
            ),
            "Share of the models; the number is the share that match the recorded result.",
            charts.legend(GROUP_NAMES),
        )
        + table(["Checker", "Models", *(o.capitalize() for o in OUTCOMES)], rows)
        + f"<p>{BAD_TRACE_NOTE}</p>"
        + "".join(
            f"<p>{e(checkers[id].name)}{':' if note else ''}{note}</p>"
            for id, d in ex.items()
            if (note := cut_short(report.examples(d)))
        )
        + skipped_note(data)
        + mw_html
        + repeatability_section(checkers, data["repeatability"], data["one_worker"])
        + '<h2 id="models">Every model</h2>'
        + examples_matrix(checkers, data, cell)
        + outcome_definitions()
    )


def results_cell(results: list[list]) -> str:
    """Each result of a model's runs and how many runs gave it."""
    lines = []
    for got, status, states, count in results:
        kind = f"{got} (exit {status})" if got in ("violation", "error") else got
        lines.append(e(kind if states is None else f"{kind}, {states} states") + f" ×{count}")
    return f"<td>{'<br>'.join(lines)}</td>"


def one_worker_note(models: dict[str, str]) -> str:
    return "".join(f"<p>{e(model)} counts with 1 worker only: {e(why)}.</p>" for model, why in sorted(models.items()))


def repeatability_section(checkers: dict[str, Checker], rep: dict[str, dict], one_worker: dict[str, str]) -> str:
    if not rep:
        return ""
    first = next(iter(rep.values()))
    workers = first["workers"]
    rows, differed, skipped, single = [], [], [], {}
    for id, d in rep.items():
        s = report.repeatability(d, nonzero=checkers[id].nonzero, one_worker=one_worker)
        cells = [
            td(f"{100 * same / n:.2f}% <small>{same}/{n}</small>", same / n) if n else td("—", "")
            for same, n in s["shares"].values()
        ]
        rows.append(
            name_cell(checkers[id])
            + td(f"{len(d['models']) - len(s['skipped'])}/{d['total']}", len(d["models"]) - len(s["skipped"]))
            + "".join(cells)
            + td(len(s["differed"]), len(s["differed"]))
        )
        for m in s["differed"]:
            differed.append(
                name_cell(checkers[id])
                + f"<td>{e(m['model'])}</td>"
                + "".join(results_cell(m["runs"].get(str(n), [])) for n in workers)
            )
        single.update(s["single"])
        skipped += [f"<li>{e(checkers[id].name)}: {e(model)}, {e(why)}</li>" for model, why in s["skipped"]]
    heads = [f"{n} worker{'s' if n > 1 else ''}" for n in workers]
    return (
        '<h2 id="repeatability">Repeatability</h2>'
        f"<p>Each model runs {first['repeats']} times at each worker count, because a search with several workers can "
        "go wrong in one run and not in the next. A share is the runs that give the verdict and, for a pass, the "
        "distinct states that the checker usually gives with one worker. It says nothing about whether that result "
        "is right, and a share of 100% does not show that no run can differ. A hosted runner has four CPUs.</p>"
        + one_worker_note(single)
        + table(["Checker", "Models", *heads, "Models that differed"], rows)
        + (
            "<h3>Every model that differed</h3>" + table(["Checker", "Model", *heads], differed, text=2 + len(workers))
            if differed
            else "<p>No model differed.</p>"
        )
        + (f"<details><summary>{len(skipped)} not repeated</summary><ul>{''.join(skipped)}</ul></details>" if skipped else "")
    )


def corpus_tier(checkers: dict[str, Checker], tier: str, results: dict[str, dict], timed_runs: dict[str, dict]) -> str:
    """One row per model with each checker's verdict, states, time and memory, and each checker's sums.

    Times come from the timing job alone, which runs every timed checker on one machine.
    """
    ids = [id for id in checkers if id in results]
    runs = {id: {r["model"]: r for r in results[id]["runs"]} for id in ids}
    first = results[ids[0]]
    models = sorted(first["expected"])
    timed = report.timings(results, timed_runs)
    shared, perf = report.performance(timed)
    places = report.ranks(perf, "cpu_range")
    times = {id: {r["model"]: r for r in timed[id]["runs"] if "rounds" in r and r["outcome"] == "agree"} for id in ids}

    def cell(id: str, model: str) -> str:
        r = runs[id].get(model)
        if r is None:
            return td("—", "")
        outcome = e(r["outcome"])
        if r["outcome"] in GROUPS["disputed"]:
            outcome = f'<span class="bad">{outcome}</span>'
        below = [f"{compact(r['states'])} dist"] if r.get("states") is not None else []
        if t := times[id].get(model):
            below.append(f"{t['cpu_seconds']:.1f} s · {t['rss_mb']:.0f} MB")
        return td(outcome + (f'<br><span class="muted">{" · ".join(below)}</span>' if below else ""), r["outcome"])

    rows = []
    for model in models:
        want, states = first["expected"][model]
        rows.append(
            td(e(model).replace("/", "/<wbr>"), None, "wrap")
            + td(e(first["notes"].get(model, want)), None, "")
            + td(f"{states:,}" if states else "—", states or "")
            + td(f"{first['limits'][model]:.0f} s", first["limits"][model])
            + "".join(cell(id, model) for id in ids)
        )
    sums = []
    for id in ids:
        solved = sum(r["outcome"] == "agree" for r in runs[id].values())
        p = perf[id]
        sums.append(
            name_cell(checkers[id])
            + td(f"{solved}/{len(models)}", solved)
            + ranged(p["cpu_seconds"], p["cpu_range"], ".1f", place=places.get(id))
            + ranged(p["seconds"], p["seconds_range"], ".1f")
            + ranged(p["rss_mb"], p["rss_range"], ".0f")
        )
    sources = ", ".join(
        f'<a href="{e(s["repo"])}/tree/{e(s["commit"])}">{e(s["repo"].removeprefix("https://github.com/"))}</a> '
        f"(<code>{e(s['commit'][:7])}</code>, {e(s['license'])})"
        for s in sorted(first["sources"], key=lambda s: s["repo"])
    )
    dates = sorted({results[id]["date"] for id in ids})
    return (
        f'<h2 id="{e(tier)}">{e(tier.capitalize())}</h2><p>{sources}. Measured {e(" to ".join(sorted({dates[0], dates[-1]})))}.</p>'
        + table(
            ["Checker", "Recorded results", f"CPU time (s), {shared} models", "Wall time (s)", "Memory (MB)"]
            if shared
            else ["Checker", "Recorded results", "CPU time (s)", "Wall time (s)", "Memory (MB)"],
            sums,
        )
        + table(["Model", "Recorded", "States", "Limit", *(checker_link(checkers[id]) for id in ids)], rows, text=2)
    )


def corpus_page(checkers: dict[str, Checker], data: dict) -> str:
    lead = (
        '<p class="lead">Public specs beyond tlaplus/Examples, pinned at commits, in tiers.</p>'
        f"<p>{BAD_TRACE_NOTE}</p>"
        "<p>The recorded result is one TLC run of the model as its repository publishes it, so a difference is a "
        "dispute, not a verdict on either side. Where a model leaves deadlock checking on and TLC reports a deadlock, "
        "it reads <b>deadlock (as configured)</b>: that is the spec's configuration, not a checker's defect.</p>"
        "<p>Times come from one job on one hosted runner, where the checkers take turns on each model for several "
        f"rounds. A time is the median of the rounds, with the least and most below it. A checker that gets fewer than "
        f"{report.TIMED_SHARE:.0%} of a tier's models right is not timed there, and only models every timed checker "
        "gets right are timed and summed.</p>"
    )
    tiers = "".join(
        corpus_tier(checkers, tier, results, data["corpus_timing"].get(tier, {}))
        for tier, results in data["corpus"].items()
        if results
    )
    return lead + (tiers or "<p>No run yet.</p>")


def seconds(x: float | None) -> str:
    return "—" if x is None else f"{x:.1f} s"


def compact(x: float | None) -> str:
    if x is None:
        return "—"
    for unit, scale in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(x) >= scale:
            return f"{x / scale:.1f}{unit}"
    return f"{x:.0f}"


def metric(x: float | None, fmt: str | None, *, exposed: bool | None) -> str:
    if x is not None:
        return td(compact(x) if fmt is None else format(x, fmt), x)
    return td('<span class="muted">not exposed</span>', "") if exposed is False else td("—", "")


def ranged(x: float | None, spread: tuple[float, float] | None, fmt: str, *, place: str | None = None) -> str:
    """A cell with the median of the rounds and, below it, the least and most, and the checker's place."""
    if x is None:
        return td("—", "")
    below = [f"#{place}"] if place else []
    if spread:
        below.append(f"{spread[0]:{fmt}} to {spread[1]:{fmt}}")
    return td(f"{x:{fmt}}" + (f'<br><span class="muted">{" · ".join(below)}</span>' if below else ""), x)


def cpu_time_figure(checkers: dict[str, Checker], timing: dict) -> str:
    shared, perf = report.performance(timing)
    places = report.ranks(perf, "cpu_range")

    def label(id: str, p: dict) -> str:
        if not p.get("cpu_range"):
            return seconds(p["cpu_seconds"])
        low, high = p["cpu_range"]
        return f"#{places[id]} · {seconds(p['cpu_seconds'])} ({low:.1f} to {high:.1f})"

    return charts.figure(
        "CPU time on tlaplus/Examples",
        charts.bars(
            [(checkers[id].name, p["cpu_seconds"], label(id, p)) for id, p in perf.items()],
            "CPU time",
            scale=True,
        ),
        f"CPU seconds for the {shared} models every timed checker solves, all together. Lower is better. "
        "A model some checker does not solve is left out, so this says nothing of the models only some solve.",
    )


def scaling_section(checkers: dict[str, Checker], scaling: dict[str, dict]) -> str:
    """Each checker's wall-clock time at each worker count: no speedup is claimed."""
    if not scaling:
        return ""
    stats = {id: report.scaling(d) for id, d in scaling.items()}
    counts = sorted({n for s in stats.values() for n in s["seconds"]})
    rounds = min(d.get("rounds", 1) for d in scaling.values())

    def cell(s: dict, n: int) -> str:
        if n not in s["seconds"]:
            return td("—", "")
        mid, low, high = s["seconds"][n]
        if rounds == 1:
            return td(f"{mid:.1f}", mid)
        _, one_low, one_high = s["seconds"][counts[0]]
        tie = " (tie)" if n != counts[0] and low <= one_high and one_low <= high else ""
        return td(f'{mid:.1f}{tie}<br><span class="muted">{low:.1f} to {high:.1f}</span>', mid)

    rows = [
        name_cell(checkers[id]) + td(f"{s['models']}/{s['total']}", s["models"]) + "".join(cell(s, n) for n in counts)
        for id, s in stats.items()
    ]
    machines = sorted({d["machine"] for d in scaling.values()})
    method = (
        f"A job for each model runs every checker in turn on one runner, {rounds} times, so a sum spans several runners. "
        "A cell is the median of the rounds, with "
        "the least and most below it; (tie) marks a time whose range overlaps the same checker's one-worker range."
        if rounds > 1
        else "These results hold one run of each, so they show no spread: small differences are noise."
    )
    return (
        '<h2 id="scaling">Time by worker count (provisional)</h2>'
        f"<p>Wall-clock seconds for {max(s['total'] for s in stats.values())} fixed models of tlaplus/Examples at "
        f"{', '.join(map(str, counts))} workers, summed, on a GitHub-hosted runner ({e(', '.join(machines))}). "
        f"{method} A model counts only if the checker reaches the recorded result in every run, so checkers with "
        "different counts in the Models column did not run the same work.</p>"
        "<p>This is not a speedup measurement. The models take seconds or less, so for the faster checkers much of "
        "a time is startup, and a hosted runner has four CPUs. It does not show how a checker scales on larger "
        "models or machines.</p>" + table(["Checker", "Models", *(f"{n} worker{'s' if n > 1 else ''} (s)" for n in counts)], rows)
    )


def rerun_note(checkers: dict[str, Checker], data: dict) -> str:
    """Names the checkers timed at another revision than their other results, until they are measured again."""
    ex = data["examples"]
    names = [
        e(c.name)
        for id, c in checkers.items()
        if id in ex
        and any((d := data.get(t, {}).get(id)) and d.get("revision") != ex[id].get("revision") for t in ("timing", "scaling"))
    ]
    if not names:
        return ""
    return (
        f"<p><b>Being re-run: {', '.join(names)}.</b> The times here and the results on the other pages come from "
        "different revisions, so read neither as final.</p>"
    )


def performance_page(checkers: dict[str, Checker], data: dict) -> str:
    ex = data["timing"]
    if not ex:
        return "<p>No run yet.</p>"
    rounds = min((d["rounds"] for d in ex.values() if "rounds" in d), default=1)
    shared, perf = report.performance(ex)
    shared_pass, perf_pass = report.performance(ex, kind="pass")
    places = report.ranks(perf_pass, "cpu_range")
    shared_viol, perf_viol = report.performance(ex, kind="violation")
    rows, memory, gen_rates, dist_rates = [], [], [], []
    for id in sorted(ex, key=lambda id: (order.place(places.get(id)), order.name(checkers[id].name))):
        s, p, ep = report.examples(data["examples"][id]), perf[id], perf_pass[id]
        exposed = ep["exposes_metrics"]
        rows.append(
            name_cell(checkers[id])
            + (td(places[id], places[id].rstrip("=")) if id in places else td("—", ""))
            + td(f"{s['solved']}/{s['total']}", s["solved"])
            + ranged(ep["cpu_seconds"], ep.get("cpu_range"), ".1f")
            + ranged(ep["seconds"], ep.get("seconds_range"), ".1f")
            + ranged(ep["rss_mb"], ep.get("rss_range"), ".0f")
            + metric(ep["depth"], ",", exposed=exposed)
            + metric(ep["generated"], ",", exposed=exposed)
            + metric(ep["states"], ",", exposed=exposed)
            + metric(ep["generated_per_min"], None, exposed=exposed)
            + metric(ep["distinct_per_min"], None, exposed=exposed)
        )
        memory.append((checkers[id].name, p["rss_mb"], "—" if p["rss_mb"] is None else f"{p['rss_mb']:.0f} MB"))
        gen_rates.append((checkers[id].name, ep["generated_per_min"], f"{compact(ep['generated_per_min'])}/min"))
        dist_rates.append((checkers[id].name, ep["distinct_per_min"], f"{compact(ep['distinct_per_min'])}/min"))

    # The counterexample table says CPU time: least first, and a checker without one last.
    viol_rows = [
        name_cell(checkers[id])
        + ranged(vp["cpu_seconds"], vp.get("cpu_range"), ".1f")
        + ranged(vp["seconds"], vp.get("seconds_range"), ".1f")
        + ranged(vp["rss_mb"], vp.get("rss_range"), ".0f")
        for id, vp in sorted(
            perf_viol.items(),
            key=lambda item: (item[1]["cpu_seconds"] is None, item[1]["cpu_seconds"], order.name(checkers[item[0]].name)),
        )
    ]

    rate_charts = ""
    if any(v is not None for _, v, _ in gen_rates):
        rate_charts += charts.figure(
            "States generated per minute",
            charts.bars(gen_rates, "States generated per minute", higher=True, scale=True),
            f"Total states generated divided by wall-clock minutes on the {shared_pass} shared exhaustive models. Higher is better.",
        )
    if any(v is not None for _, v, _ in dist_rates):
        rate_charts += charts.figure(
            "Distinct states per minute",
            charts.bars(dist_rates, "Distinct states per minute", higher=True, scale=True),
            f"Total distinct states divided by wall-clock minutes on the {shared_pass} shared exhaustive models. Higher is better.",
        )

    def cell(id: str, r: dict) -> str:
        if r["outcome"] != "agree":
            return td(run_link(id, r, f'<span class="muted">{e(r["outcome"])}</span>'), "")
        cpu = r.get("cpu_seconds")
        gen_pm, dist_pm = report.run_rates(r)
        parts = []
        if r.get("depth") is not None:
            parts.append(f"d={r['depth']}")
        if r.get("generated") is not None:
            parts.append(f"{compact(r['generated'])} gen")
        if r.get("states") is not None:
            parts.append(f"{compact(r['states'])} dist")
        if gen_pm is not None:
            parts.append(f"{compact(gen_pm)}/m")
        if dist_pm is not None:
            parts.append(f"{compact(dist_pm)} d/m")
        if parts:
            extra = f'<br><span class="muted">{" · ".join(parts)}</span>'
        elif perf[id]["exposes_metrics"] is False or "generated" in r or "depth" in r:
            extra = '<br><span class="muted">not exposed</span>'
        else:
            extra = ""
        if "rounds" in r:
            each = [one["cpu_seconds"] for one in r["rounds"]]
            extra = f'<br><span class="muted">{min(each):.1f} to {max(each):.1f} s</span>{extra}'
        return td(f'{seconds(cpu)} <span class="muted">{r["rss_mb"]:.0f} MB</span>{extra}', "" if cpu is None else cpu)

    machines = sorted({d["machine"] for d in ex.values()})
    untimed = [checkers[id].name for id, d in data["examples"].items() if not report.timed(d)]
    unexposed = [checkers[id].name for id, p in perf.items() if p["exposes_metrics"] is False]
    counterexample_section = (
        f'<h2 id="counterexamples">Counterexample discovery</h2>'
        f"<p>The {shared_viol} shared models where a violation is expected. Because each checker stops at its first "
        "counterexample, time depends on exploration order and state counts are not compared.</p>"
        + table(["Checker", "CPU time (s)", "Wall time (s)", "Memory (MB)"], viol_rows)
        if shared_viol
        else ""
    )
    return rerun_note(checkers, data) + (
        '<p class="lead">Each checker\'s time, memory, and state-exploration throughput on tlaplus/Examples.</p>'
        + (
            f"<p>Every timed checker takes turns on each model on one GitHub-hosted runner ({e(', '.join(machines))}), "
            f"with one worker, for {rounds} rounds, each round starting with the next checker. Each job times some "
            "of the models, and the times are summed over all of them. "
            "A number is the median of the rounds, with the least and most below it. Checkers whose CPU time ranges "
            "overlap share a place (2=). The range shows the noise of one machine on one day, not how another "
            "machine would rank the checkers.</p>"
            if rounds > 1
            else f"<p>These results hold one run per model, each checker on its own GitHub-hosted runner "
            f"({e(', '.join(machines))}), so they show no spread: small differences are noise.</p>"
        )
        + "<p>On small models the times mostly measure startup, which for TLC includes starting the JVM.</p>"
        f"<p>Every number below is taken over the same {shared} models ({shared_pass} exhaustive, {shared_viol} "
        f"counterexample): those every timed checker solves. A checker that solves fewer than {report.TIMED_SHARE:.0%} "
        "of the models is not timed with them"
        + (f"; that leaves out {e(', '.join(untimed))}" if untimed else "")
        + '. The <a href="{ROOT}report/index.html">Report</a> page times those beside TLC.</p>'
        + (
            f"<p>{e(', '.join(unexposed))} {'does' if len(unexposed) == 1 else 'do'} not expose these metrics "
            "(depth, states generated, distinct states).</p>"
            if unexposed
            else ""
        )
        + cpu_time_figure(checkers, ex)
        + charts.figure(
            "Median peak memory",
            charts.bars(memory, "Memory", scale=True),
            f"Peak resident memory, median over the {shared} models every timed checker solves. TLC's includes the JVM's.",
        )
        + rate_charts
        + f'<h2 id="summary">Exhaustive verification</h2><p>The {shared_pass} shared models that pass (complete state-graph search).</p><ul>'
        "<li><b>Solved</b>: models that reach the recorded result in time across the full suite.</li>"
        "<li><b>CPU time</b>: user and system time of the checker's process, all its threads included, summed over the exhaustive models.</li>"
        "<li><b>Wall time</b>: the wall-clock time of the same runs.</li>"
        "<li><b>Memory</b>: the median peak resident memory of the same runs.</li>"
        "<li><b>Max depth</b>, <b>States generated</b>, <b>Distinct states</b>, <b>Generated / min</b>, and "
        "<b>Distinct / min</b>: from TLC-format statistics on the same exhaustive models; rates use wall-clock minutes. "
        "A checker whose output omits them is marked as not exposed.</li></ul>"
        + table(
            [
                "Checker",
                "CPU place",
                "Solved",
                "CPU time (s)",
                "Wall time (s)",
                "Memory (MB)",
                "Max depth",
                "States generated",
                "Distinct states",
                "Generated / min",
                "Distinct / min",
            ],
            rows,
        )
        + counterexample_section
        + scaling_section(checkers, data.get("scaling", {}))
        + '<h2 id="models">Every model</h2><p>CPU time, peak memory, depth, state counts, and states per minute '
        "of each run that reaches the recorded result.</p>" + examples_matrix(checkers, {**data, "examples": ex}, cell)
    )


SKIPPED = "skipped (fuzztla)"
NOT_RUNNABLE = "not runnable (no command line)"


def report_counts(d: dict) -> dict[str, int]:
    """A checker's real-specs outcomes as the report's columns. Disputed includes the missed and false violations."""
    s = report.examples(d)
    return {
        "agree": s["groups"]["agree"],
        "missed": s["counts"]["missed violation"],
        "false": s["counts"]["false violation"],
        "unsupported": s["groups"]["unsupported"],
        "failed": s["groups"]["failed"],
        "disputed": s["groups"]["disputed"],
        "total": s["total"],
    }


def report_timing(c: Checker, data: dict, perf: dict, places: dict, shared: int) -> str:
    """A checker's CPU time: ranked, beside TLC on its own models, or why there is none."""
    if not c.run:
        return td(NOT_RUNNABLE, "", "wrap")
    if c.id not in data["examples"]:
        return td("not run yet", "")
    d = data["examples"][c.id]
    s = report.examples(d)
    if not s["solved"]:
        why = f": {e(c.unsolved)}" if c.unsolved else ""
        return td(f"solves 0 of the real specs{why}", "", "wrap")
    if (p := perf.get(c.id)) and p.get("cpu_seconds") is not None:
        return td(f"{p['cpu_seconds']:.1f} s on {shared} models, place {places.get(c.id, '—')}", p["cpu_seconds"], "wrap")
    if own := data["timing_own"].get(c.id):
        both = report.timings({id: data["examples"][id] for id in own}, own)
        n, mine = report.performance(both)
        if (p := mine.get(c.id)) and p.get("cpu_seconds") is not None and (t := mine.get("tlc")):
            rounds = own[c.id].get("rounds", 1)
            return td(
                f"not ranked: {p['cpu_seconds']:.1f} s, TLC {t['cpu_seconds']:.1f} s, on {n} models, {rounds} rounds",
                "",
                "wrap",
            )
    solved = [r for r in d["runs"] if r["outcome"] == "agree"]
    total = sum(r.get("cpu_seconds") or r["seconds"] for r in solved)
    return td(f"not ranked: {total:.1f} s on the {len(solved)} models it solves, one run", "", "wrap")


def report_scaling(c: Checker, data: dict) -> str:
    if not c.run:
        return td(NOT_RUNNABLE, "", "wrap")
    if not any("{workers}" in a for a in c.run):
        return td("no worker option", "", "wrap")
    if c.id in data["examples"] and not report.examples(data["examples"][c.id])["solved"]:
        return td("solves 0 of the real specs", "", "wrap")
    if c.id not in data["scaling"]:
        return td("not run yet", "")
    s = report.scaling(data["scaling"][c.id])
    if not s["models"]:
        return td(f"solves none of the {s['total']} scaling models in every run", "", "wrap")
    times = " / ".join(f"{s['seconds'][n][0]:.1f}" for n in sorted(s["seconds"]))
    return td(f"{times} s on {s['models']}/{s['total']}", "", "wrap")


def report_page(checkers: dict[str, Checker], data: dict) -> str:
    """Every checker's coverage and performance in one table."""
    counts = {id: report_counts(d) for id, d in data["examples"].items() if id in checkers}
    shared, perf = report.performance(data["timing"])
    places = report.ranks(perf, "cpu_range")

    def by_counts(c: Checker) -> tuple:
        k = counts.get(c.id)
        if not k:
            return (c.id != "tlc", True, 0, 0, 0, 0, order.name(c.name))
        wrong = k["missed"] + k["false"]
        unchecked = (k["unsupported"] + k["failed"]) / k["total"]
        return (c.id != "tlc", False, wrong, unchecked, -k["agree"] / k["total"], k["disputed"], order.name(c.name))

    columns = ("agree", "missed", "false", "unsupported", "failed", "disputed")
    rows = []
    for c in sorted(checkers.values(), key=by_counts):
        if k := counts.get(c.id):
            cells = "".join(td(f"{k[n]}/{k['total']}" if n == "agree" else k[n], k[n]) for n in columns)
        else:
            why = NOT_RUNNABLE if not c.run else "not run yet"
            cells = td(why, "", "wrap") + td("—", "") * (len(columns) - 1)
        if not (c.preset or c.id == "tlc"):
            pbt = td(SKIPPED, "", "wrap")
        elif c.id == "tlc":
            pbt = td("the reference", "", "wrap")
        elif conf := data["conformance"].get(c.id):
            s = report.conformance(conf)
            pbt = td(f"{pct(s['share']['agree'])} agree, {s['groups']['disputed']:,} disputed", s["share"]["agree"], "wrap")
        else:
            pbt = td("not run yet", "")
        rows.append(name_cell(c) + cells + pbt + report_timing(c, data, perf, places, shared) + report_scaling(c, data))
    covered = sum(1 for id in checkers if id in counts)
    return (
        f"<p>Coverage and performance of every checker. {covered} of {len(checkers)} have coverage.</p>"
        "<p>The six counts are of the models of tlaplus/Examples, against the result Examples records, so they are "
        "taken the same way for every checker. <b>Missed</b> and <b>false</b> violations are among the <b>disputed</b>. "
        "Rows are ordered by fewer missed and false violations, then fewer unsupported and failed, then more agreement, "
        "then fewer disputed; TLC first. FuzzTLA's generated-module tracks need a FuzzTLA preset: the checkers without "
        f"one read {SKIPPED}. The overview's rank is taken on those tracks, not on this table.</p>"
        f"<p><b>CPU time</b> is ranked only for checkers that solve at least {report.TIMED_SHARE:.0%} of the models. "
        "The others are timed beside TLC on the models they solve, so their times compare with TLC's in the same cell "
        "and with no other row. <b>Scaling</b> is wall-clock seconds at 1 / 2 / 4 workers, summed over the fixed models "
        "the checker solves, so rows with different counts did not run the same work.</p>"
        + table(
            [
                "Checker",
                "Agree",
                "Missed",
                "False",
                "Unsupported",
                "Failed",
                "Disputed",
                "FuzzTLA PBT",
                "CPU time (timing)",
                "1 / 2 / 4 workers (scaling)",
            ],
            rows,
        )
    )


def findings_page(checkers: dict[str, Checker], data: dict) -> str:
    rows, bars = [], []
    counted = {c.id: report.findings(data["findings"], c.findings) for c in checkers.values() if c.findings}
    # The fewest findings first, as the chart draws them.
    for c in sorted(
        (checkers[id] for id in counted), key=lambda c: (counted[c.id]["open"] + counted[c.id]["closed"], order.name(c.name))
    ):
        f = counted[c.id]
        rows.append(name_cell(c) + td(f["open"], f["open"]) + td(f["closed"], f["closed"]))
        bars.append((c.name, {"f-open": f["open"], "f-closed": f["closed"]}))
    names = {"f-open": "open", "f-closed": "closed"}
    return (
        '<p class="lead">Defects FuzzTLA found and filed against each checker, each confirmed against TLA⁺\'s '
        "semantics.</p><p>A closed finding is fixed or answered; each checker's "
        "page lists its findings. A checker FuzzTLA has no label for has none filed yet. "
        "Findings accumulate over FuzzTLA's history, so checkers fuzzed longer (such as TLC and Apalache) "
        "have more filed findings than recently added checkers.</p>"
        + charts.figure("Findings per checker", charts.counts(bars, names, "Findings"), key=charts.legend(names))
        + table(["Checker", "Open", "Closed"], rows)
    )


def by_state(found: list[dict]) -> dict[str, list[dict]]:
    return {state: [f for f in found if f["state"] == state] for state in ("open", "closed")}


def tab_panels(name: str, panels: dict[str, str], counts: dict[str, int]) -> str:
    """Panels behind a row of tabs, the first shown; site.js switches them."""
    heads, bodies = [], []
    for i, (label, body) in enumerate(panels.items()):
        id = f"{name}-{label}"
        heads.append(
            f'<button type="button" role="tab" id="{id}-tab" aria-controls="{id}" aria-selected="{str(i == 0).lower()}"'
            f'{"" if i == 0 else ' tabindex="-1"'}>{e(label.capitalize())} <span class="muted">{counts[label]}</span></button>'
        )
        bodies.append(
            f'<div role="tabpanel" id="{id}" aria-labelledby="{id}-tab"{"" if i == 0 else " hidden"}>'
            f"{body or '<p class="muted">None.</p>'}</div>"
        )
    return f'<div class="tabs"><div role="tablist">{"".join(heads)}</div>{"".join(bodies)}</div>'


def findings_table(found: list[dict]) -> str:
    rows = [
        f'<td><a href="{FINDINGS_URL}{e(f["path"])}"><code>{e(f["id"])}</code></a></td>'
        + td(render_title(f["title"]), None, "wrap")
        for f in sorted(found, key=lambda f: f["id"])
    ]
    return table(["Finding", "Title"], rows, text=2)


def render_title(title: str) -> str:
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", e(title))


def sample(c: Checker, s: dict) -> str:
    def side(name: str, verdict: str, status: int | None, states: int | None) -> str:
        shown = f"{e(name)} {e(verdict)}" + (f", exit {status}" if status is not None else "")
        return shown + (f" ({states:,} states)" if states else "")

    document = f": {e(s['document'])}" if s.get("document") else ""
    settled = f' <span class="muted">— {e(s["judgment"])}{document}</span>' if s["judgment"] else ""
    detail = f": {e(s['detail'])}" if s["detail"] else ""
    return (
        f"<details><summary><code>{e(s['hash'][:8])}</code>: {side('TLC', s['tlc'], s.get('tlc_status'), s['tlc_states'])}, "
        f"{side(c.name, s['got'], s.get('status'), s['states'])}{detail}{settled}</summary>"
        f"<pre><code>{e(s['module'])}</code></pre></details>"
    )


def run_details(r: dict, anchor: str, about: str) -> str:
    status = "killed" if r["status"] is None else f"exit status {r['status']}"
    states = f", {r['states']:,} states" if r["states"] else ""
    output = r.get("output")  # older results kept none
    return (
        f'<details id="run-{e(anchor)}"><summary><code>{e(r["model"])}</code>: {outcome_label(r["outcome"])}, {status}{states}, '
        f"{r['seconds']:.1f} s</summary><p>{about}</p>"
        + (f"<pre><code>{e(output)}</code></pre>" if output else '<p class="muted">No output kept.</p>')
        + "</details>"
    )


def model_table(c: Checker, checkers: dict[str, Checker], results: dict[str, dict], *, link: bool) -> str:
    """A timed checker's time, rate and memory on each model, beside TLC's."""
    sides = list(dict.fromkeys((c.id, "tlc")))
    sides = [id for id in sides if id in results]
    runs = {id: {r["model"]: r for r in results[id]["runs"]} for id in sides}
    expected = results[c.id]["expected"]

    def spread_of(r: dict, key: str) -> tuple[float, float] | None:
        each = [one[key] for one in r.get("rounds", [])]
        return (min(each), max(each)) if each else None

    def cells(id: str, model: str) -> list[str]:
        r = runs[id].get(model)
        if r is None:
            return [td("—", "")] * 4
        if r["outcome"] != "agree":
            text = outcome_label(r["outcome"])
            return [td(run_link(id, r, text) if link and id == c.id else text, "")] + [td("—", "")] * 3
        # A search that stops at a counterexample covers a share of the states that depends on its order.
        rate = None
        if expected.get(model, [""])[0] == "pass" and r.get("states") is not None and r["seconds"] > 0:
            rate = r["states"] / r["seconds"]
        return [
            ranged(r.get("cpu_seconds"), spread_of(r, "cpu_seconds"), ".1f"),
            ranged(r["seconds"], spread_of(r, "seconds"), ".1f"),
            td("—", "") if rate is None else td(compact(rate), rate),
            ranged(r["rss_mb"], spread_of(r, "rss_mb"), ".0f"),
        ]

    rows = []
    for model in sorted(runs[c.id]):
        by_side = [cells(id, model) for id in sides]
        rows.append(
            td(e(model).replace("/", "/<wbr>"), None, "wrap") + "".join(x for xs in zip(*by_side, strict=True) for x in xs)
        )
    heads = [
        checker_link(checkers[id]) + f": {what}"
        for what in ("CPU time (s)", "wall time (s)", "distinct states / s", "memory (MB)")
        for id in sides
    ]
    return table(["Model", *heads], rows)


def performance_of(c: Checker, checkers: dict[str, Checker], data: dict) -> str:
    """The performance track on tlaplus/Examples, and on each corpus tier's timed models."""
    suites = [("tlaplus/Examples", data["timing"], True)]
    for tier, results in data["corpus"].items():
        # A corpus check's own run shares no machine with the others', so only the timing job's numbers count.
        timed_runs = data["corpus_timing"].get(tier, {})
        timed = report.timings(results, timed_runs)
        suites.append((f"{tier.capitalize()} corpus", {id: d for id, d in timed.items() if id in timed_runs}, False))
    out = []
    for name, results, link in suites:
        if c.id not in results:
            continue
        out.append(f"<h3>{e(name)}</h3>")
        solved, models = report.shared(results)
        if c.id not in solved:
            d = results[c.id]
            s = report.examples(d)
            out.append(
                "<p>Not timed: no timed run of it yet.</p>"
                if report.timed(d)
                else f"<p>Not timed.{cut_short(s)}</p>"
                if s["unrun"]
                else f"<p>Not timed with the others: it reaches {s['solved']} of {s['total']} recorded results, fewer than "
                f'{report.TIMED_SHARE:.0%}. The <a href="{{ROOT}}report/index.html">Report</a> page times it beside TLC.</p>'
            )
            if link:
                out.append(
                    "<p>Each model's one run, on a hosted runner of its own, beside TLC's: times from different "
                    "machines compare only roughly, and a model it does not solve shows its outcome.</p>"
                    + model_table(c, checkers, data["examples"], link=link)
                )
            continue
        _, perf = report.performance(results)
        places = report.ranks(perf, "cpu_range")
        out.append(
            f"<p>Totals over the {len(models)} models every timed checker solves, and the median peak memory. On a small model the time and the "
            "rate mostly measure startup.</p>"
            + table(
                ["Checker", "CPU time (s)", "Wall time (s)", "Memory (MB)"],
                [
                    name_cell(checkers[id])
                    + ranged(p["cpu_seconds"], p["cpu_range"], ".1f", place=places.get(id))
                    + ranged(p["seconds"], p["seconds_range"], ".1f")
                    + ranged(p["rss_mb"], p["rss_range"], ".0f")
                    for id in dict.fromkeys((c.id, "tlc"))
                    if id in solved and (p := perf[id])
                ],
            )
            + "<h4>Every model</h4>"
            + model_table(c, checkers, results, link=link)
        )
    if not out:
        return "<p>No performance run yet.</p>"
    return rerun_note({c.id: c}, data) + "".join(out)


def coverage_of(c: Checker, data: dict) -> str:
    d = data["coverage"].get(c.id)
    if not d:
        return "<p>No feature coverage run yet.</p>"
    s = report.coverage(d)
    runs = {r["feature"]: r for r in d["runs"]}
    rows = [
        td(e(f["category"]), None, "") + td(e(f["name"]), None, "wrap") + feature_cell(runs.get(f["id"])) for f in d["features"]
    ]
    return (
        f"<p>Revision {revision_label(c, d)} reaches the expected verdict and state count on {s['supported']} of "
        f"{s['total']} targeted specs, on {e(d['date'])}{ci_link(d)}.</p>"
        + table(["Category", "Feature", "Outcome"], rows, text=3)
    )


def conformance_of(c: Checker, data: dict) -> str:
    """Verdicts on specs people write, against what TLC gives on them."""
    out = [
        "<p>A verdict is compared with TLC's: on tlaplus/Examples with the result its manifest records, on a corpus "
        "model with one TLC run. A difference is a dispute, not yet a defect.</p><h3>tlaplus/Examples</h3>"
    ]
    if ex := data["examples"].get(c.id):
        s = report.examples(ex)
        differ = sorted((r for r in ex["runs"] if r["outcome"] != "agree"), key=lambda r: r["model"])
        out.append(
            f"<p>{s['groups']['agree']} of {s['total']} models reach the recorded result, on {e(ex['date'])}{ci_link(ex)}."
            f"{cut_short(s)}</p>" + charts.segmented([(c.name, parts(s["groups"]))], GROUP_NAMES, "Outcomes")
        )
        if differ:
            out.append(
                "<p>Each model where it does not, with the end of its output.</p>"
                + "".join(run_details(r, r["model"], model_name(r["model"])) for r in differ)
            )
    else:
        out.append("<p>No real-specs run yet.</p>")
    tiers = [(tier, results[c.id]) for tier, results in data["corpus"].items() if c.id in results]
    for tier, d in tiers:
        s = report.examples(d)
        out.append(
            f"<h3>{e(tier.capitalize())} corpus</h3><p>{s['groups']['agree']} of {s['total']} models reach the recorded "
            f"result, on {e(d['date'])}{ci_link(d)}.</p>"
            + "".join(
                run_details(r, f"{tier}/{r['model']}", e(d["notes"].get(r["model"], d["expected"][r["model"]][0])))
                for r in sorted(d["runs"], key=lambda r: r["model"])
                if r["outcome"] != "agree"
            )
        )
    if not tiers:
        out.append("<h3>Corpus</h3><p>No corpus run yet.</p>")
    return "".join(out)


# Each campaign, and what a module's result is compared with in it.
CAMPAIGNS = {
    "conformance": ("Differential conformance (PBT)", "Compared with TLC on generated modules."),
    "gbt": ("Graph-based testing (GBT)", "Compared with the outcomes computed from generated state graphs."),
    "mt": (
        "Metamorphic testing (MT)",
        "The checker compared with itself on an equivalent rewrite, so one that is consistently wrong passes.",
    ),
}


def fuzztla_of(c: Checker, data: dict) -> str:
    """The campaigns on FuzzTLA's generated modules, and the findings it filed."""
    out = []
    tlc = report.tlc_conformance(data["conformance"]) if c.id == "tlc" else None
    if tlc:
        out.append(
            f"<p>TLC is one side of every PBT campaign. Of the {tlc['total']:,} modules compared, {tlc['defects']} "
            f"disputes were settled against TLC: {tlc['per_1k']:.2f} per 1,000.</p>"
        )
    campaigns = {track: d for track in CAMPAIGNS if (d := data[track].get(c.id))}
    if not (campaigns or tlc):
        out.append(
            "<p>No FuzzTLA run yet.</p>"
            if c.preset or c.id == "tlc"
            else "<p>No FuzzTLA results: FuzzTLA has no preset for it, so no campaign runs it.</p>"
        )
    for track, (title, against) in CAMPAIGNS.items() if campaigns else ():
        d = campaigns.get(track)
        if d is None:
            # TLC is PBT's other side, so it has no PBT campaign of its own.
            if not (track == "conformance" and tlc):
                why = ": it exits 1 for every failure, which GBT cannot run" if track == "gbt" and c.nonzero else " yet"
                out.append(f"<h3>{title}</h3><p>No run{why}.</p>")
            continue
        s = report.conformance(d)
        out.append(
            f"<h3>{title}</h3><p>{against} Revision {revision_label(c, d)}, {s['compared']:,} compared modules "
            f"({s['excluded']:,} excluded of {s['total']:,} generated) on {e(d['date'])}{ci_link(d)}: "
            f"{pct(s['share']['agree'])} agree.</p>"
            + charts.legend(GROUP_NAMES)
            + charts.segmented([(c.name, parts(s["groups"]))], GROUP_NAMES, "Outcomes")
            + table(
                ["Outcome", "Modules"],
                [
                    *(td(o, None, "") + td(n, n) for o, n in s["counts"].items() if n),
                    *((td("excluded", None, "") + td(s["excluded"], s["excluded"]),) if s["excluded"] else ()),
                ],
            )
        )
        if track == "conformance":
            j = s["judgments"]
            out.append(
                f"<p>Of the disputes, {j['checker defect']} were settled against {e(c.name)}, {j['TLC defect']} against "
                f"TLC, {j['documented difference']} as documented differences, and {j['unresolved']} are unresolved.</p>"
            )
            for outcome, samples in sorted(d["samples"].items()):
                out.append(
                    f"<h4>{e(outcome.capitalize())}</h4>"
                    + "".join(sample(c, x) for x in sorted(samples, key=lambda x: x["hash"]))
                )
    found = by_state(report.findings(data["findings"], c.findings)["list"])
    if any(found.values()):
        panels = {state: findings_table(fs) if fs else "" for state, fs in found.items()}
        out.append('<h3 id="findings">Findings</h3>' + tab_panels("findings", panels, {k: len(v) for k, v in found.items()}))
    else:
        out.append('<h3 id="findings">Findings</h3><p>None filed.</p>')
    return "".join(out)


def checker_page(c: Checker, checkers: dict[str, Checker], data: dict) -> str:
    out = [
        f'<p class="lead"><a href="{e(c.repo)}">{e(c.repo.removeprefix("https://"))}</a>, in {e(c.language)}.{unstable_note(c)}</p>'
    ]
    out.append(versions_of(c, data))
    if c.note:
        out.append(f"<p>{markdown.markdown(c.note).removeprefix('<p>').removesuffix('</p>')}</p>")
    if c.repo == DISCLOSED_REPO:
        out.append('<p class="muted"><a href="#disclosure">Disclosure</a></p>')
    for id, title, body in (
        ("performance", "Performance", performance_of(c, checkers, data)),
        ("coverage", "Feature coverage", coverage_of(c, data)),
        ("conformance", "Conformance with TLC", conformance_of(c, data)),
        ("fuzztla", "FuzzTLA report", fuzztla_of(c, data)),
    ):
        out.append(f'<h2 id="{id}">{title}</h2>{body}')
    if c.repo == DISCLOSED_REPO:
        out.append(f'<p id="disclosure"><b>Disclosure.</b> {e(DISCLOSURE)}</p>')
    return "".join(out)


def doc_page(name: str) -> str:
    text = (ROOT / "docs" / name).read_text().split("\n", 1)[1]  # the page's title is its h1
    return markdown.markdown(text, extensions=["tables", "fenced_code", "toc"])


def provenance() -> str:
    """Where this build came from: in CI, the commit and the run, and the raw results it published."""
    run, date = ci_run(), time.strftime("%Y-%m-%d")
    if not run:
        return f"Built locally on {date}."
    sha = os.environ["GITHUB_SHA"]
    return (
        f'Built on {date} from <a href="{theme.REPO}/commit/{sha}"><code>{sha[:7]}</code></a> by '
        f'<a href="{e(run)}">workflow run {e(os.environ["GITHUB_RUN_ID"])}</a>. '
        f'<a href="{theme.REPO}/tree/gh-pages/results">Raw results</a>.'
    )


def page(slug: str, title: str, section: str, description: str, body: str) -> dict:
    return {"slug": slug, "title": title, "section": section, "description": description, "body": body}


def build(results: Path, out: Path, checkers: dict[str, Checker], examples_dir: Path | None = None) -> None:
    data = report.load(results)
    # Which models allow one worker only is read from their specs, so a site built without them has none.
    data["one_worker"] = one_worker_models(examples_dir) if examples_dir else {}
    data["temporal"] = temporal_models(examples_dir) if examples_dir else set()
    checkers, data = order.ranked(checkers, data)
    pages = [
        page("", "Overview", "Overview", theme.TAGLINE, overview(checkers, data)),
        page(
            "conformance",
            "Conformance",
            "Tracks",
            "TLC and each checker on the same generated TLA⁺ modules.",
            conformance_page(checkers, data),
        ),
        page(
            "coverage",
            "Coverage",
            "Tracks",
            "Feature coverage matrix and practical TLA⁺ fragment support per checker.",
            coverage_page(checkers, data),
        ),
        page(
            "real-specs",
            "Real specs",
            "Tracks",
            "Each checker on the models of tlaplus/Examples.",
            real_specs_page(checkers, data),
        ),
        page(
            "performance",
            "Performance",
            "Tracks",
            "Each checker's own time and memory on tlaplus/Examples.",
            performance_page(checkers, data),
        ),
        page(
            "corpus",
            "Corpus",
            "Tracks",
            "Each checker on public specs beyond tlaplus/Examples, pinned at commits.",
            corpus_page(checkers, data),
        ),
        page(
            "report",
            "Report",
            "Tracks",
            "Every checker's coverage and performance.",
            report_page(checkers, data),
        ),
        page("findings", "Findings", "Tracks", "Confirmed defects FuzzTLA filed, per checker.", findings_page(checkers, data)),
        *(
            page(f"checkers/{c.id}", c.name, "Checkers", f"{c.name} in the TLA⁺ Arena.", checker_page(c, checkers, data))
            for c in checkers.values()
        ),
        page(
            "methodology",
            "Methodology",
            "About",
            "How the arena measures correctness and performance.",
            doc_page("methodology.md"),
        ),
        page("roadmap", "Roadmap", "About", "Planned improvements to TLA⁺ Arena.", doc_page("roadmap.md")),
    ]
    footer = f'{provenance()} <a href="{theme.REPO}/blob/main/CONTRIBUTING.md">Contribute or report a problem</a>.'
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    (out / "assets" / "site.css").write_text(theme.CSS.strip() + "\n")
    (out / "assets" / "site.js").write_text(theme.JS.strip() + "\n")
    (out / "assets" / "logo.svg").write_text(theme.LOGO_FILE + "\n")
    for i, p in enumerate(pages):
        dest = out / theme.page_href(p["slug"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(theme.render(pages, i, TABS, footer))
    if results.exists():
        shutil.copytree(results, out / "results")  # the raw results, for anyone to check
    (out / "CNAME").write_text(theme.DOMAIN + "\n")
    (out / ".nojekyll").write_text("")
    verify_links(out)
    print(f"Built {len(pages)} pages into {out}")


def verify_links(out: Path) -> None:
    broken = []
    for p in sorted(out.rglob("*.html")):
        for href in re.findall(r'href="([^"#]+)', p.read_text()):
            if not href.startswith(("http://", "https://")) and not (p.parent / href).exists():
                broken.append(f"{p.relative_to(out)} -> {href}")
    if broken:
        raise SystemExit("Broken links:\n  " + "\n  ".join(broken))
