"""arena: run a track for one checker, or build the site from the results."""

from __future__ import annotations

import argparse
import json
import os
import secrets
from pathlib import Path

from . import bump, compare, coverage, examples, findings, fuzz, plan, repeat, site, timing
from .registry import RESULTS, load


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

    p = commands.add_parser("corpus", help="check the models of one corpus tier with CHECKER")
    p.add_argument("checker")
    p.add_argument("tier", help="corpora/TIER.toml")
    p.add_argument("--sources", type=Path, required=True, help="where each source is fetched to")
    p.add_argument("--tool", action="append", default=[], help="NAME=PATH, for {NAME} in checkers.toml's commands")
    p.add_argument("--library", type=Path, action="append", default=[], help="modules to stage beside each spec")
    p.add_argument("--timeout", type=float, default=300, help="seconds per check")
    p.add_argument("--memory", type=float, default=8192, help="MB of resident memory per check (Linux only)")

    p = commands.add_parser("corpus-timing", help="time the checkers that a tier's results let us time, taking turns")
    p.add_argument("tier", help="corpora/TIER.toml")
    p.add_argument("--sources", type=Path, required=True, help="where each source is fetched to")
    p.add_argument("--tool", action="append", default=[], help="NAME=PATH, for {NAME} in checkers.toml's commands")
    p.add_argument("--library", type=Path, action="append", default=[], help="modules to stage beside each spec")
    p.add_argument("--timeout", type=float, default=300, help="seconds per check")
    p.add_argument("--memory", type=float, default=8192, help="MB of resident memory per check (Linux only)")
    p.add_argument("--rounds", type=int, default=timing.ROUNDS, help="times each check runs")

    suite = argparse.ArgumentParser(add_help=False)
    suite.add_argument("--examples", type=Path, required=True, help="a tlaplus/Examples checkout")
    suite.add_argument("--tool", action="append", default=[], help="NAME=PATH, for {NAME} in checkers.toml's commands")
    suite.add_argument("--library", type=Path, action="append", default=[], help="modules to stage beside each spec")
    suite.add_argument("--timeout", type=float, default=300, help="seconds per check")
    suite.add_argument("--memory", type=float, default=8192, help="MB of resident memory per check (Linux only)")
    timed = argparse.ArgumentParser(add_help=False, parents=[suite])
    timed.add_argument("--rounds", type=int, default=timing.ROUNDS, help="times each check runs")
    p = commands.add_parser("timing", parents=[timed], help="time the checkers that results/examples lets us time, taking turns")
    p.add_argument("--shard", type=int, default=0, help="which shard of the models to time, from 0")
    p.add_argument("--shards", type=int, default=1)
    p = commands.add_parser("scaling", parents=[timed], help="time fixed models at 1, 2, and 4 workers, taking turns")
    p.add_argument("checker", nargs="+")
    p.add_argument("--shard", type=int, default=0, help="which shard of the models to time, from 0")
    p.add_argument("--shards", type=int, default=1)
    p = commands.add_parser("timing-own", parents=[timed], help="time CHECKER beside TLC on the models it solves")
    p.add_argument("checker")

    p = commands.add_parser("compare", parents=[timed], help="time a Manyan build with and without -comp beside ttla")
    p.add_argument("binary", type=Path)
    p.add_argument("--commit", required=True, help="the soasme/manyan commit BINARY is built from")
    p.add_argument("--base", type=Path, help="an earlier build, to run with -jit beside BINARY's")
    p.add_argument("--base-commit", help="the soasme/manyan commit --base is built from")
    p.add_argument("--out", type=Path, required=True)

    p = commands.add_parser("untimed", help="print the checkers timed beside TLC only, as JSON")
    p.add_argument("--among", type=json.loads, help="a JSON list: print only those of them")
    p = commands.add_parser("plan", help="print the workflow's outputs: each track's checkers, and the seed")
    p.add_argument("--fuzztla", type=Path, required=True, help="a FuzzTLA clone holding its history")
    p = commands.add_parser("merge-shards", help="join the results of the jobs of TRACK into results/TRACK")
    p.add_argument("track", choices=("timing", "scaling"))
    p.add_argument("shards", type=Path)

    p = commands.add_parser("repeatability", parents=[suite], help="repeat every model at 1, 4, and 8 workers")
    p.add_argument("checker")
    p.add_argument("--runs", type=int, default=repeat.RUNS, help="times each model runs at each worker count")
    p.add_argument("--shard", type=int, default=0, help="which shard of the models to run, from 0")
    p.add_argument("--shards", type=int, default=1)
    p.add_argument("--budget", type=float, default=5 * 3600, help="seconds after which no run starts")
    p.add_argument("--max-runtime", default="00:01:00", help="largest runtime Examples records, hh:mm:ss")

    p = commands.add_parser("coverage", help="run targeted TLA+ feature coverage tests with CHECKER")
    p.add_argument("checker")
    p.add_argument("--tool", action="append", default=[], help="NAME=PATH, for {NAME} in checkers.toml's commands")
    p.add_argument("--library", type=Path, action="append", default=[], help="modules to stage beside each spec")
    p.add_argument("--timeout", type=float, default=60, help="seconds per check")
    p.add_argument("--memory", type=float, default=4096, help="MB of resident memory per check (Linux only)")

    commands.add_parser("findings", help="count FuzzTLA's findings per checker")

    p = commands.add_parser("fetch", help="unpack CHECKER's release archive, if it comes as one")
    p.add_argument("checker")

    p = commands.add_parser("bump", help="pin CHECKER to the latest release of its repository")
    p.add_argument("checker")

    p = commands.add_parser("site", help="build the site from the results")
    p.add_argument("out", type=Path)
    p.add_argument("--results", type=Path, default=RESULTS)
    p.add_argument("--examples", type=Path, help="a checkout of tlaplus/Examples, to find the one-worker models")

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
    elif args.command == "corpus":
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        print(
            examples.run_tier(
                checkers[args.checker],
                args.tier,
                args.sources.resolve(),
                [library.resolve() for library in args.library],
                tools,
                timeout=args.timeout,
                memory_mb=args.memory,
            )
        )
    elif args.command == "corpus-timing":
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        print(
            timing.tier(
                args.tier,
                checkers,
                args.sources.resolve(),
                [library.resolve() for library in args.library],
                tools,
                timeout=args.timeout,
                memory_mb=args.memory,
                rounds=args.rounds,
            )
        )
    elif args.command == "untimed":
        print(json.dumps([id for id in timing.untimed(RESULTS, checkers) if args.among is None or id in args.among]))
    elif args.command == "plan":
        env = os.environ
        outputs = plan.plan(
            checkers,
            RESULTS,
            repo=args.fuzztla,
            only=env.get("ONLY", "").split(),
            tracks=env.get("TRACKS", ""),
            weekly=env.get("EVENT") == "schedule",
            seed=int(env["SEED"]) if env.get("SEED") else None,
            run_id=int(env.get("GITHUB_RUN_ID", "0")),
        )
        for name, value in outputs.items():
            print(f"{name}={json.dumps(value)}")
    elif args.command == "merge-shards":
        timing.merge_shards(args.shards, RESULTS / args.track)
    elif args.command == "compare":
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        print(
            compare.run(
                checkers,
                args.binary.resolve(),
                args.commit,
                args.examples.resolve(),
                [library.resolve() for library in args.library],
                tools,
                args.out.resolve(),
                timeout=args.timeout,
                memory_mb=args.memory,
                rounds=args.rounds,
                base=(args.base.resolve(), args.base_commit) if args.base else None,
            )
        )
    elif args.command in ("timing", "scaling", "timing-own"):
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        if args.command == "timing":
            ids, names = timing.timed_models(RESULTS)
            names = timing.shard(names, args.shard, args.shards)
            workers = (1,)
        elif args.command == "timing-own":
            ids, workers = [args.checker, "tlc"], (1,)
            names = timing.solves(RESULTS)[args.checker]
        else:
            # Every checker given, on the models it solves; each job may time only some of the models.
            ids, workers = args.checker, timing.WORKERS
            names = set[str](timing.SCALING_MODELS[args.shard :: args.shards])
        examples_dir = args.examples.resolve()
        print(
            timing.run(
                f"timing-own/{args.checker}" if args.command == "timing-own" else args.command,
                [checkers[id] for id in ids],
                timing.examples_models(examples_dir, names),
                workers,
                [library.resolve() for library in args.library],
                tools,
                about={
                    "examples": examples_dir.name.rsplit("-", 1)[-1][:12],
                    **({"fixed_models": len(timing.SCALING_MODELS)} if args.command == "scaling" else {}),
                },
                solves=timing.solves(RESULTS) if args.command == "scaling" else None,
                timeout=args.timeout,
                memory_mb=args.memory,
                rounds=args.rounds,
            )
        )
    elif args.command == "repeatability":
        tools = {name: str(Path(path).resolve()) for name, path in (tool.split("=", 1) for tool in args.tool)}
        print(
            repeat.run(
                checkers[args.checker],
                args.examples.resolve(),
                [library.resolve() for library in args.library],
                tools,
                runs=args.runs,
                shard=args.shard,
                shards=args.shards,
                budget=args.budget,
                timeout=args.timeout,
                memory_mb=args.memory,
                max_runtime=args.max_runtime,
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
    elif args.command == "bump":
        print(bump.latest(checkers[args.checker], checkers))
    elif args.command == "fetch":
        checkers[args.checker].fetch()
    elif args.command == "findings":
        print(findings.run())
    else:
        site.build(args.results, args.out, checkers, args.examples and args.examples.resolve())


if __name__ == "__main__":
    main()
