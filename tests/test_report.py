from arena import report


def campaign(corpus="c", cleared=0, **counts):
    return {"corpus_id": corpus, "cleared": cleared, "counts": {"agree": 1000 - sum(counts.values()), **counts}}


def test_ranking_puts_soundness_before_failures_and_shows_ties():
    missed = {"missed violation": 1}
    data = {
        "conformance": {
            "tlc": campaign(),
            "unsound": campaign(**missed),
            "fails": campaign(crash=500),
            "tied-a": campaign(),
            "tied-b": campaign(),
            "cleared": campaign(cleared=1, **missed),
            "stale": campaign("old"),
            "nonzero": campaign(),
        },
        "gbt": {id: campaign("g") for id in ("unsound", "fails", "tied-a", "tied-b", "cleared", "stale")},
    }
    places = {id: r["place"] for id, r in report.ranking(data).items()}
    assert places == {
        "tied-a": "1=",
        "tied-b": "1=",
        "cleared": "1=",
        "fails": "4",
        "unsound": "5",
        "stale": None,
        "nonzero": None,
    }
