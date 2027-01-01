"""The order of rows on every page, decided here.

Lists of checkers run by rank, then name. A page that states its own score, such as the
CPU place or the agreement share, sorts by that score instead. Lists of models, corpora and
findings run by name, and versions run newest first. Every sort breaks a tie by name, so
the same results give the same page.
"""

from __future__ import annotations

import math

from . import report
from .registry import Checker

# The per-checker tracks of report.load, and those that hold one such dict per corpus tier.
TRACKS = ("conformance", "gbt", "mt", "coverage", "examples", "multiworker", "repeatability", "scaling", "timing")
TIERED = ("corpus", "corpus_timing", "timing_own")


def name(text: str) -> str:
    """A sort key that ignores case, so `tla-rs` and `TLC` fall where a reader looks for them."""
    return text.casefold()


def place(place: str | None) -> float:
    """A place such as "2=" as a number. A checker without one sorts after every place."""
    return int(place.rstrip("=")) if place else math.inf


def ranked(checkers: dict[str, Checker], data: dict) -> tuple[dict[str, Checker], dict]:
    """The checkers and every track's results by rank: TLC, the reference, first, then name."""
    places = {id: r["place"] for id, r in report.ranking(data).items()}
    ids = sorted(checkers, key=lambda id: (id != "tlc", place(places.get(id)), name(checkers[id].name)))
    position = {id: i for i, id in enumerate(ids)}

    def arrange(results: dict) -> dict:
        return dict(sorted(results.items(), key=lambda item: position.get(item[0], len(position))))

    data = {
        **data,
        **{track: arrange(data[track]) for track in TRACKS},
        **{track: {tier: arrange(results) for tier, results in data[track].items()} for track in TIERED},
    }
    return {id: checkers[id] for id in ids}, data
