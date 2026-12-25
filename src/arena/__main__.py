"""arena: run a track for one checker, or build the site from the results."""

from __future__ import annotations

import argparse
import os
import secrets
from pathlib import Path

from . import coverage, examples, findings, fuzz, release, site, timing
from .registry import RESULTS, fuzztla, load


def main() -> None:
    parser = argparse.ArgumentParser(prog="arena", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("conformance", help="run a FuzzTLA campaign (PBT, GBT, or MT) for CHECKER")
    p.add_argument("checker")
    p.add_argument("--corpora", type=Path, required=True, help="where the corpus goes")
    p.add_argument("--how", choices=fuzz.TECHNIQUES, default="pbt", help="FuzzTLA technique: pbt, gbt, or mt")
    p.add_argument("--entries", type=int, default=10000)
    p.add_argument("--seed", type=int, help="the corpus's seed; a fresh one when omitted")
    p.add_argument("--timeout", type=int, default=60, help="seconds per check")
    p.add_argument("--max-cpus", type=int, default=os.cpu_count())

    p = commands.add_parser("examples", help="check tlaplus/Examples' models with CHECKER")
    p.add_argument("checker")
    p.add_argument("--examples", type=Path, required=True, help="a tlaplus/Examples checkout")
    p.add_argument("--tool", action="append", default=[], help="NAME=PATH, for {NAME} in checkers.toml's commands")
    p.add_argument("--library", type=Path, action="append", default=[], help="modules to stage beside each spec")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--timeout", type=float, default=300, help="seconds per check")
    p.add_argument("--memory", type=float, default=8192, help="MB of resident memory per check (Linux only)")
    p.add_argument("--max-runtime", default="00:01:00", help="largest runtime Examples records, hh:mm:ss")
    p.add_argument("--only", default="", help="models whose path contains this")
    p.add_argument("--out", type=Path, default=None, help="output JSON path (default: results/examples/<checker>.json)")

    timed = argparse.ArgumentParser(add_help=False)
    timed.add_argument("--examples", type=Path, required=True, help="a tlaplus/Examples checkout")
    timed.add_argument("--tool", action="append", default=[], help="NAME=PATH, for {NAME} in checkers.toml's commands")
    timed.add_argument("--library", type=Path, action="append", default=[], help="modules to stage beside each spec")
    timed.add_argument("--timeout", type=float, default=300, help="seconds per check")
    timed.add_argument("--memory", type=float, default=8192, help="MB of resident memory per check (Linux only)")
    timed.add_argument("--rounds", type=int, default=timing.ROUNDS, help="times each check runs")
    commands.add_parser("timing", parents=[timed], help="time the checkers that results/examples lets us time, taking turns")
    p = commands.add_parser("scaling", parents=[timed], help="time fixed models at 1, 2, and 4 workers, taking turns")
    p.add_argument("checker", nargs="+")

    p = commands.add_parser("coverage", help="run targeted TLA+ feature coverage tests with CHECKER")
    p.add_argument("checker")
    p.add_argument("--tool", action="append", default=[], help="NAME=PATH, for {NAME} in checkers.toml's commands")
    p.add_argument("--library", type=Path, action="append", default=[], help="modules to stage beside each spec")
    p.add_argument("--timeout", type=float, default=60, help="seconds per check")
    p.add_argument("--memory", type=float, default=4096, help="MB of resident memory per check (Linux only)")

    p = commands.add_parser("release", help="download CHECKER from a tlaplus-mc-standalone release")
    p.add_argument("checker")
    p.add_argument("--release", required=True, help="the release's name, such as 20261224")
    p.add_argument("--sha256", required=True, help="the SHA-256 of the release's SHA256SUMS")

    commands.add_parser("findings", help="count FuzzTLA's findings per checker")

    p = commands.add_parser("site", help="build the site from the results")
    p.add_argument("out", type=Path)
    p.add_argument("--results", type=Path, default=RESULTS)

    args = parser.parse_args()
    checkers = load()
    if args.command == "conformance":
        print(
            fuzz.run(
                checkers[args.checker],
                args.corpora,
                entries=args.entries,
                seed=secrets.randbits(31) if args.seed is None else args.seed,
                timeout=args.timeout,
                max_cpus=args.max_cpus,
                how=args.how,
            )
        )
    elif args.command == "examples":
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        print(
            examples.run(
                checkers[args.checker],
                args.examples.resolve(),
                [library.resolve() for library in args.library],
                tools,
                workers=args.workers,
                timeout=args.timeout,
                memory_mb=args.memory,
                max_runtime=args.max_runtime,
                only=args.only,
                out=args.out,
            )
        )
    elif args.command in ("timing", "scaling"):
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        if args.command == "timing":
            ids, names = timing.timed_models(RESULTS)
            workers = (1,)
        else:
            ids, names, workers = args.checker, set[str](timing.SCALING_MODELS), timing.WORKERS
        print(
            timing.run(
                args.command,
                [checkers[id] for id in ids],
                names,
                workers,
                args.examples.resolve(),
                [library.resolve() for library in args.library],
                tools,
                timeout=args.timeout,
                memory_mb=args.memory,
                rounds=args.rounds,
            )
        )
    elif args.command == "coverage":
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        print(
            coverage.run(
                checkers[args.checker],
                tools,
                [library.resolve() for library in args.library],
                timeout=args.timeout,
                memory_mb=args.memory,
            )
        )
    elif args.command == "release":
        staged = fuzztla() / "target" / "checkers"
        print(release.stage(args.checker, args.release, args.sha256, staged))
    elif args.command == "findings":
        print(findings.run())
    else:
        site.build(args.results, args.out, checkers)


if __name__ == "__main__":
    main()
