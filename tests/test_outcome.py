import pytest

from arena.outcome import GROUP_OF, OUTCOMES, classify, same_error, tally, verdict_of_status, violated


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
        ("error", (75, 76), False, "kind differs"),
        ("error", (75, 1), True, "agree"),
    ],
)
def test_classify_compares_the_exit_status(verdict, statuses, nonzero, outcome):
    other, got = statuses
    assert classify(verdict, verdict, nonzero=nonzero, other_status=other, got_status=got) == outcome


def test_every_outcome_has_one_group():
    assert set(GROUP_OF) == set(OUTCOMES)
    assert tally(["agree", "agree", "crash"]) == {**dict.fromkeys(OUTCOMES, 0), "agree": 2, "crash": 1}


def test_75_and_255_are_one_kind_and_150_and_151_only_for_one_error():
    def kind(tlc, got, verdict="error", **kwargs):
        return classify(verdict, verdict, other_status=tlc, got_status=got, **kwargs)

    assert kind(255, 75) == kind(75, 255) == "agree"
    assert kind(255, 77) == "kind differs"
    assert kind(151, 150, "unsupported") == "kind differs"
    assert kind(151, 150, "unsupported", same=True) == "agree"
    message = "Error: The invariant of Inv is equal to FALSE."
    assert same_error(message, message)
    assert not same_error(message, "parse error")


@pytest.mark.parametrize(
    "declined",
    [
        "warpspec: interpreter declined: ENABLED outside a state",
        # As WarpSpec fef03c7 words it, alone and in a campaign's detail.
        "unsupported: unresolved reference to CalculateHash in Nano",
        "WarpSpec exited with status 1\nunsupported: liveness: PROPERTY Prop: a temporal formula outside the fragment",
    ],
)
def test_a_declined_spec_is_unsupported_by_its_message_not_its_status(declined):
    assert verdict_of_status(1, output=declined) == "unsupported"
    assert verdict_of_status(1) == "error"
    assert verdict_of_status(1, output="Error: the operator is unsupported: Foo") == "error"


@pytest.mark.parametrize(
    ("tlc", "got", "statuses", "outcome"),
    [
        # TLC errors or refuses, and the checker declines.
        ("error", "unsupported", (75, 1), "agree"),
        ("unsupported", "unsupported", (150, 1), "agree"),
        # TLC gives a verdict, and the checker declines.
        ("pass", "unsupported", (0, 1), "unsupported"),
        ("violation", "unsupported", (12, 1), "unsupported"),
        # Both error: the kinds are compared.
        ("error", "error", (75, 76), "kind differs"),
        ("error", "error", (75, 255), "agree"),
        # The checker cannot parse input TLC parsed, whatever TLC then did.
        ("pass", "unsupported", (0, 150), "unsupported"),
        ("violation", "unsupported", (12, 150), "unsupported"),
        ("error", "unsupported", (75, 150), "unsupported"),
    ],
)
def test_a_decline_agrees_where_tlc_rejects(tlc, got, statuses, outcome):
    assert classify(tlc, got, other_status=statuses[0], got_status=statuses[1]) == outcome


@pytest.mark.parametrize(
    ("status", "output"),
    [
        (3, "unsupported: POSTCONDITION"),
        (3, "Error: unsupported: 6:8: unsupported expression"),
        (255, "M.tla:3:10: type input error: Expected a type annotation"),
        (4, "M | refused | failed: parsing"),
    ],
)
def test_a_spec_a_checker_says_it_does_not_check_is_unsupported(status, output):
    assert verdict_of_status(status, output=output) == "unsupported"


def test_a_decline_counts_only_with_its_own_status():
    assert verdict_of_status(255, output="unsupported: then an error") == "error"
    assert verdict_of_status(3, output="type input error:") == "error"
    assert classify("error", "unsupported", got_status=3) == "agree"
    assert classify("pass", "unsupported", got_status=3) == "unsupported"


@pytest.mark.parametrize(
    "output,names",
    [
        ("Error: Invariant Small is violated.", ("Small",)),
        ("Error: Invariant Init1 is violated by the initial state:", ("Init1",)),
        ("Error: Property P is violated by the initial state:", ("P",)),
        ("Error: Action property Act is violated.", ("Act",)),
        ("Error: Temporal property Live was violated.", ("Live",)),
        ("Error: Temporal properties B and A were violated.", ("A", "B")),
        ("Error: Temporal properties A, B, and C were violated.", ("A", "B", "C")),
        ("Error: Temporal properties were violated.", ()),
        (
            "Error: Action property line 13, col 11 to line 13, col 22 of module P is violated.",
            ("line 13, col 11 to line 13, col 22 of module P",),
        ),
    ],
)
def test_violated_reads_the_names_tlc_prints(output, names):
    assert violated(output) == names


@pytest.mark.parametrize(
    "got_names,outcome",
    [(("A", "B"), "agree"), (("A",), "kind differs"), (("C",), "kind differs"), ((), "agree")],
)
def test_one_exit_status_with_another_property_name_is_another_kind(got_names, outcome):
    assert (
        classify("violation", "violation", other_status=13, got_status=13, other_names=("B", "A"), got_names=got_names) == outcome
    )


@pytest.mark.parametrize(
    "got_names,outcome",
    [
        (("line 1, col 1 to line 1, col 9 of module M",), "agree"),
        (("line 2, col 1 to line 2, col 9 of module M",), "kind differs"),
        (("Refines",), "agree"),
    ],
)
def test_a_location_is_compared_with_a_location_only(got_names, outcome):
    tlc = ("line 1, col 1 to line 1, col 9 of module M",)
    assert classify("violation", "violation", other_status=13, got_status=13, other_names=tlc, got_names=got_names) == outcome
