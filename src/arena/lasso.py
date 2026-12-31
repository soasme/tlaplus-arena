"""A liveness counterexample, checked by TLC itself.

The checker's trace becomes a module whose only behaviour is that lasso, which TLC
checks twice: it must be a behaviour of the model's specification, fairness
included, and it must break a property of the model's configuration. So a trace is
judged for validity, not compared with TLC's: another lasso, longer or shorter,
passes too. Under VIEW or SYMMETRY a loop may close only up to the view or a
permutation, TLC's own traces too, and under ALIAS a trace need not show the
variables, so those are not judged.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .registry import fuzztla

HEADER = re.compile(r"^(?:State (\d+): (.*)|(?:\d+: )?Back to state:? (\d+).*)$")
CONJUNCT = re.compile(r"^(?:/\\ )?(\w+) = (.*)$")
# The configuration file's keywords; each starts a section.
KEYWORDS = {
    *("SPECIFICATION", "INIT", "NEXT", "VIEW", "SYMMETRY", "ALIAS", "POSTCONDITION", "CHECK_DEADLOCK", "_PERIODIC"),
    *("_RL_REWARD", "TRACE"),
    *(
        f"{word}{plural}"
        for word in ("CONSTANT", "INVARIANT", "PROPERTY", "CONSTRAINT", "ACTION_CONSTRAINT")
        for plural in ("", "S")
    ),
    "PROPERTIES",
}
COMMENT = re.compile(r"\(\*.*?\*\)|\\\*[^\n]*", re.DOTALL)
TIMEOUT = 60  # seconds for each of TLC's two checks


def lasso(output: str) -> tuple[list[dict[str, str]], int] | None:
    """The trace's states, and the index of the state its loop goes back to; None where `output` has no lasso.

    A trace that ends by stuttering loops on its last state. A trace that ends otherwise,
    as that of a violated action property does, is not a lasso.
    """
    states: list[dict[str, str]] = []
    loop, name = None, ""
    for line in output.splitlines():
        if found := HEADER.match(line):
            number, text, back = found.groups()
            name = ""
            if back or text.startswith("Back to state"):
                loop = int(back or re.findall(r"\d+", text)[0]) - 1
                break
            if int(number) != len(states) + 1:
                if int(number) != 1:
                    return None
                states = []
            if text.startswith("Stuttering"):
                loop = len(states) - 1
                break
            states.append({})
        elif not states:
            continue
        elif found := CONJUNCT.match(line):
            name = found[1]
            states[-1][name] = found[2]
        elif line.strip() and name:
            states[-1][name] += "\n" + line
        else:
            name = ""
    if loop is None or not 0 <= loop < len(states) or not states[0] or any(s.keys() != states[0].keys() for s in states):
        return None
    return states, loop


def sections(config: str) -> list[tuple[str, list[str]]]:
    """The configuration's keywords, each with the words that follow it."""
    found: list[tuple[str, list[str]]] = []
    for word in COMMENT.sub(" ", config).split():
        if word in KEYWORDS:
            found.append((word, []))
        elif found:
            found[-1][1].append(word)
    return found


def model_values(constants: str, states: list[dict[str, str]]) -> list[str]:
    """The model values of the constants section that the states hold: the trace module declares them too."""
    given = {w for value in re.findall(r"=\s*(\{[^}]*\}|\S+)", constants) for w in re.findall(r"\b[A-Za-z_]\w*", value)}
    declared = set(re.findall(r"(\w+)\s*(?:=|<-)", constants))
    held = {w for s in states for v in s.values() for w in re.findall(r"\b[A-Za-z_]\w*", re.sub(r'"[^"]*"', "", v))}
    return sorted((given - declared - {"TRUE", "FALSE"}) & held)


def properties(config: list[tuple[str, list[str]]]) -> list[str]:
    """The properties a configuration's sections list."""
    return [word for keyword, following in config if keyword in ("PROPERTY", "PROPERTIES") for word in following]


def module(name: str, states: list[dict[str, str]], loop: int, behaviour: str, values_declared: list[str]) -> str:
    """The module ArenaLasso: `name` extended, stepping through the states and round the loop for ever."""
    variables = list(states[0])

    def values(state: dict[str, str], prime: str) -> str:
        return " /\\ ".join(f"{v}{prime} = ({state[v]})" for v in variables)

    steps = [(i, i + 1) for i in range(len(states) - 1)] + [(len(states) - 1, loop)]
    moves = [f"arena_i = {i + 1} /\\ arena_i' = {j + 1} /\\ {values(states[j], chr(39))}" for i, j in steps]
    every = f"<<arena_i, {', '.join(variables)}>>"
    extends = "TLC" if any(":>" in v or "@@" in v for s in states for v in s.values()) else ""
    return "\n".join(
        [
            "---- MODULE ArenaLasso ----",
            f"EXTENDS {name}" + (f", {extends}" if extends else ""),
            "VARIABLE arena_i",
            *([f"CONSTANTS {', '.join(values_declared)}"] if values_declared else []),
            f"ArenaInit == arena_i = 1 /\\ {values(states[0], '')}",
            "ArenaNext ==",
            *(f"    \\/ {move}" for move in moves),
            f"ArenaSpec == ArenaInit /\\ [][ArenaNext]_{every} /\\ WF_{every}(ArenaNext)",
            f"ArenaBehaviour == {behaviour}",
            "====",
            "",
        ]
    )


def tlc_command(community: str) -> list[str]:
    """The pinned TLC, with the modules checkers are given."""
    jars = [fuzztla() / "target" / jar for jar in ("tla2tools.jar", "gson.jar", "mailapi.jar")]
    return ["java", "-XX:+UseSerialGC", "-cp", ":".join(map(str, [*jars, Path(community) / "modules.jar"])), "tlc2.TLC"]


def check(directory: Path, name: str, config: Path, output: str, tlc: list[str], named: tuple[str, ...] = ()) -> str:
    """ "valid" or "invalid" for the lasso in `output` on the module `name` under `config`, both in
    `directory`; "" where there is none to judge, and "unjudged" where TLC could not judge it. The lasso
    must break one of `named`, where those are all properties of the configuration, and else any of them.
    `tlc` is TLC's command line without its arguments."""
    found = lasso(output)
    if not found:
        return ""
    states, loop = found
    found_sections = sections(config.read_text(errors="replace"))
    words = dict(found_sections)
    constants = [
        word for keyword, following in found_sections if keyword.startswith("CONSTANT") for word in ("CONSTANTS", *following)
    ]
    if words.keys() & {"VIEW", "SYMMETRY", "ALIAS"}:
        return ""
    checked_properties = properties(found_sections)
    if words.get("SPECIFICATION"):
        behaviour = words["SPECIFICATION"][0]
    elif words.get("INIT") and words.get("NEXT"):
        behaviour = f"{words['INIT'][0]} /\\ [][{words['NEXT'][0]}]_<<{', '.join(states[0])}>>"
    else:
        return ""
    if not checked_properties:
        return ""
    if named and set(named) <= set(checked_properties):
        checked_properties = list(named)
    declared = model_values(" ".join(constants), states)
    constants += [word for value in declared for word in ("CONSTANTS", value, "=", value)]
    (directory / "ArenaLasso.tla").write_text(module(name, states, loop, behaviour, declared))
    statuses = []
    for checked in (["ArenaBehaviour"], checked_properties):
        lines = [*constants, "SPECIFICATION ArenaSpec", "PROPERTIES", *checked]
        (directory / "ArenaLasso.cfg").write_text("\n".join(lines) + "\n")
        command = [*tlc, "-workers", "1", "-deadlock", "-metadir", "arena-states", "-config", "ArenaLasso.cfg"]
        try:
            run = subprocess.run([*command, "ArenaLasso.tla"], cwd=directory, capture_output=True, timeout=TIMEOUT)
        except (OSError, subprocess.TimeoutExpired):
            return "unjudged"
        statuses.append(run.returncode)
    behaves, breaks = statuses
    if behaves not in (0, 12, 13) or breaks not in (0, 12, 13):
        return "unjudged"
    return "valid" if behaves == 0 and breaks != 0 else "invalid"
