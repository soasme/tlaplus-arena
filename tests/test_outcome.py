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
        ("error", "unsupported", (None, None), False, "agree"),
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


def test_every_outcome_has_one_group():
    assert set(GROUP_OF) == set(OUTCOMES)
    assert tally(["agree", "agree", "crash"]) == {**dict.fromkeys(OUTCOMES, 0), "agree": 2, "crash": 1}
