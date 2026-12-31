"""How a checker's result compares with another's, for every track.

No checker is an oracle. Two results that differ are a dispute, named for
what differs, not for who is right. Only a judgment against TLA+'s semantics,
a finding filed against one side, settles which one is wrong.
"""

from __future__ import annotations

import re

VERDICTS = ("pass", "violation", "unsupported", "error", "crash", "timeout", "out of memory")
REJECTS = ("unsupported", "error")

# The outcomes, grouped as the site counts them.
GROUPS = {
    "agree": ("agree",),
    "unsupported": ("unsupported",),
    "failed": ("crash", "timeout", "out of memory", "unconfirmed"),
    "disputed": ("missed violation", "false violation", "error disputed", "kind differs", "state count", "bad trace"),
}
OUTCOMES = tuple(o for group in GROUPS.values() for o in group)
GROUP_OF = {o: group for group, outcomes in GROUPS.items() for o in outcomes}

# The disputes that say a checker is unsound, or that it reports a bug that is not there.
VIOLATION_DISPUTES = ("missed violation", "false violation")

# How a dispute was settled: by a finding against the checker or against TLC,
# by a document of a known difference where TLA+ leaves the result open, or not yet.
JUDGMENTS = ("checker defect", "TLC defect", "documented difference", "unresolved")

# TLC's exit statuses: 10 to 14 a violation, 150 and 151 a spec or config it cannot parse.
VIOLATION_STATUSES = range(10, 15)
PARSE_STATUSES = (150, 151)
# TLC stops an evaluation on an error with 75 or, on its general error path, 255.
EVALUATION_STATUSES = (75, 255)
# What TLC says, with 151, of an invariant that is constantly FALSE.
CONSTANT_FALSE = re.compile(r"The invariant of (\w+) is equal to FALSE")
# TLC's line that names what a violation broke. An invariant or a property it cannot name, one
# written out in place, it gives by its location in a module.
LOCATION = r"line \d+, col \d+ to line \d+, col \d+ of module \w+"
NAMES = r"[\w!]+(?:(?:, (?:and )?| and )[\w!]+)*"
VIOLATED = re.compile(
    rf"\b(?:Invariant|Action property|Temporal propert(?:y|ies)|Property) ({LOCATION}|{NAMES}) (?:is|was|were) violated"
)
# What a checker's output says, by the exit status it says it with, where it does not check a spec.
# Only the stable start of a line is matched, so that a reworded reason still counts, and only
# with that status: WarpSpec prints `unsupported:` too where it goes on to exit 255 with an error.
DECLINED = {
    status: re.compile(pattern, re.MULTILINE | re.IGNORECASE)
    for status, pattern in {
        # WarpSpec's `warpspec: interpreter declined` up to 67b6b00, `unsupported:` since;
        # AemiFormal where it cannot read the syntax.
        1: r"^(?:warpspec: \w+ declined|unsupported\b|aformal: (?:lex|parse) error)",
        2: r"^.*\bis not supported$",  # tla-mc
        3: r"^(?:Error: )?unsupported:",  # dive and diodor
        4: r"\| refused \|",  # tlac
        255: r"type input error:",  # Apalache, on a spec without type annotations
    }.items()
}


def same_error(output: str, other: str) -> bool:
    """Whether two outputs report an error that one tool may exit 150 for and another 151."""
    found = [CONSTANT_FALSE.search(text) for text in (output, other)]
    return None not in found and len({match[1] for match in found if match}) == 1


def violated(output: str) -> tuple[str, ...]:
    """The invariants or properties the first violation line of `output` names, sorted, or the location it gives;
    none where it gives neither."""
    found = VIOLATED.search(output)
    if not found:
        return ()
    return (found[1],) if re.fullmatch(LOCATION, found[1]) else tuple(sorted(re.split(r", (?:and )?| and ", found[1])))


def another(names: tuple[str, ...], other: tuple[str, ...]) -> bool:
    """Whether two `violated` results say different things were broken. A name and a location may be one
    property, so they are not compared, and neither is nothing."""
    located = [bool(re.fullmatch(LOCATION, found[0])) for found in (names, other) if found]
    return len(located) == 2 and located[0] == located[1] and set(names) != set(other)


def one_kind(status: int, other: int, *, same: bool = False) -> bool:
    """Whether two exit statuses name one kind of failure; `same` is what same_error found."""
    pair = {status, other}
    return len(pair) == 1 or pair == set(EVALUATION_STATUSES) or same and pair == set(PARSE_STATUSES)


def verdict_of_status(status: int, *, nonzero: bool = False, output: str = "") -> str:
    """The verdict of a TLC-compatible exit status.

    A negative status, or 129 to 149 as a shell reports one, is a signal.
    """
    if status == 0:
        return "pass"
    if status < 0 or 128 < status < 150:
        return "crash"
    if status in DECLINED and DECLINED[status].search(output):
        return "unsupported"
    if nonzero:
        return "error"
    if status in VIOLATION_STATUSES:
        return "violation"
    if status in PARSE_STATUSES:
        return "unsupported"
    return "error"


def classify(
    other: str,
    got: str,
    other_states: int | None = None,
    got_states: int | None = None,
    *,
    nonzero: bool = False,
    other_status: int | None = None,
    got_status: int | None = None,
    same: bool = False,
    other_names: tuple[str, ...] = (),
    got_names: tuple[str, ...] = (),
) -> str:
    """The outcome of a checker that gave `got` where the other side gave `other`.

    The other side is TLC in a campaign, or the result a spec records. Where it rejects the
    input, a checker that declines it (unsupported with a status of DECLINED) agrees: a decline has
    no kind.
    Otherwise a crash, a timeout, running out of memory and an unsupported spec are the checker's
    own, and every other difference is a dispute. Two violations, or two rejections, agree only
    on the same kind: the verdict's name and, where both exit statuses are known, statuses that
    one_kind takes as one. With `nonzero`, the checker's statuses say nothing about the kind,
    and its violations are errors, so an error against a violation is unconfirmed.
    Two violations must also not break different things (`another`).
    """
    if got == "unsupported" and got_status in DECLINED:
        return "agree" if other in REJECTS else got
    if got in ("crash", "timeout", "out of memory", "unsupported") and got != other:
        return got
    if other == got or other in REJECTS and got in REJECTS:
        if not nonzero:
            if other != got or (
                other_status is not None and got_status is not None and not one_kind(other_status, got_status, same=same)
            ):
                return "kind differs"
            if got == "violation" and another(other_names, got_names):
                return "kind differs"
        if got == "pass" and None not in (other_states, got_states) and other_states != got_states:
            return "state count"
        return "agree"
    if nonzero and got == "error" and other == "violation":
        return "unconfirmed"
    if other == "violation" and got == "pass":
        return "missed violation"
    if other == "pass" and got == "violation":
        return "false violation"
    return "error disputed"


def tally(outcomes: list[str]) -> dict[str, int]:
    """Counts per outcome, every outcome present."""
    counts = dict.fromkeys(OUTCOMES, 0)
    for outcome in outcomes:
        counts[outcome] += 1
    return counts
