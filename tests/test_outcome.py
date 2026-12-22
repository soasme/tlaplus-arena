import pytest

from arena.outcome import GROUP_OF, OUTCOMES, classify, tally, verdict_of_status


@pytest.mark.parametrize(
    ("status", "nonzero", "verdict"),
    [
        (0, False, "pass"),
        (12, False, "violation"),
        (13, False, "violation"),
        (11, False, "violation"),
        (150, False, "unsupported"),
        (75, False, "error"),
        (255, False, "error"),
        (-9, False, "crash"),
        (137, False, "crash"),
        (1, True, "error"),
        (12, True, "error"),
        (-11, True, "crash"),
    ],
)
def test_verdict_of_status(status, nonzero, verdict):
    assert verdict_of_status(status, nonzero=nonzero) == verdict


@pytest.mark.parametrize(
    ("other", "got", "states", "nonzero", "outcome"),
    [
        ("pass", "pass", (5, 5), False, "agree"),
        ("pass", "pass", (5, None), False, "agree"),
        ("pass", "pass", (5, 6), False, "state count"),
        ("violation", "violation", (5, 6), False, "agree"),
        ("error", "unsupported", (None, None), False, "unsupported"),
        ("unsupported", "unsupported", (None, None), False, "agree"),
        ("unsupported", "error", (None, None), False, "kind differs"),
        ("unsupported", "error", (None, None), True, "agree"),
        # Violation disputes keep direction: missed (unsound) vs false violation.
        ("violation", "pass", (None, None), False, "missed violation"),
        ("pass", "violation", (None, None), False, "false violation"),
        ("pass", "error", (None, None), False, "error disputed"),
        ("error", "pass", (None, None), False, "error disputed"),
        ("error", "violation", (None, None), False, "error disputed"),
        ("violation", "error", (None, None), False, "error disputed"),
        ("violation", "error", (None, None), True, "unconfirmed"),
        ("pass", "error", (None, None), True, "error disputed"),
        ("pass", "unsupported", (None, None), False, "unsupported"),
        ("pass", "timeout", (None, None), False, "timeout"),
        ("error", "crash", (None, None), False, "crash"),
    ],
)
def test_classify(other, got, states, nonzero, outcome):
    assert classify(other, got, *states, nonzero=nonzero) == outcome


@pytest.mark.parametrize(
    ("verdict", "statuses", "nonzero", "outcome"),
    [
        ("violation", (12, 12), False, "agree"),
        ("violation", (13, 12), False, "kind differs"),
        ("violation", (11, None), False, "agree"),
        ("error", (75, 255), False, "kind differs"),
        ("error", (75, 1), True, "agree"),
    ],
)
def test_classify_compares_the_exit_status(verdict, statuses, nonzero, outcome):
    other, got = statuses
    assert classify(verdict, verdict, nonzero=nonzero, other_status=other, got_status=got) == outcome


def test_every_outcome_has_one_group():
    assert set(GROUP_OF) == set(OUTCOMES)
    assert tally(["agree", "agree", "crash"]) == {**dict.fromkeys(OUTCOMES, 0), "agree": 2, "crash": 1}
