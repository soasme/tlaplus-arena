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
        "cleared": "3",
        "fails": "4",
        "unsound": "5",
        "stale": None,
        "nonzero": None,
    }


def test_ranking_breaks_ties_by_agreement_and_then_disputes():
    violation = {"missed violation": 1}
    data = {
        "conformance": {
            "agrees": campaign(),
            "disagrees": campaign(**{"state count": 10}),
            "same-a": campaign(**{"state count": 20}),
            "same-b": campaign(**{"state count": 20}),
            "unsound": campaign(**violation),
        },
    }
    places = {id: r["place"] for id, r in report.ranking(data).items()}
    assert places == {"agrees": "1", "disagrees": "2", "same-a": "3=", "same-b": "3=", "unsound": "5"}


def test_ranking_breaks_an_agreement_tie_by_disputes():
    # Both show 99.0% agreement and nothing unsupported or failed.
    data = {"conformance": {"fewer": campaign(), "more": campaign()}}
    data["conformance"]["fewer"]["counts"] = {"agree": 9900, "state count": 100}
    data["conformance"]["more"]["counts"] = {"agree": 9896, "state count": 104}
    places = {id: r["place"] for id, r in report.ranking(data).items()}
    assert places == {"fewer": "1", "more": "2"}
