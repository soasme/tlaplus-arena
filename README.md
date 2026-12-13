# TLA⁺ Arena

An in-depth analysis of TLA⁺ model checkers, conformance first and performance
second, measured on the same inputs: <https://tlaplus-leaderboard.julin.ai>. It answers
[tlaplus/model-checker-hardening#435](https://github.com/tlaplus/model-checker-hardening/issues/435).

It has four tracks:

- **Conformance**: [FuzzTLA](https://github.com/tlaplus/model-checker-hardening) generates
  TLA⁺ modules, and TLC and each checker check every one. No checker is the oracle:
  a disagreement is a dispute until a FuzzTLA finding settles it against one side.
  Disputes, unsupported features and crashes are counted apart.
- **Real specs**: the models of [tlaplus/Examples](https://github.com/tlaplus/Examples),
  each checker, TLC included, compared with the results and state counts Examples records.
- **Performance**: each checker's own time and memory on those models, TLC included.
- **Findings**: the defects FuzzTLA filed against each checker, and against TLC and Apalache.

GitHub Actions runs every track each week and publishes the site and its raw results to
`gh-pages` ([`arena.yml`](.github/workflows/arena.yml)).
[Methodology](docs/methodology.md) defines each number and says how to add a checker.

## Running it

You need JDK 25, Maven, [uv](https://docs.astral.sh/uv/), and the toolchain of the checker.

```sh
make conformance CHECKER=manyan ENTRIES=1000
make examples CHECKER=manyan MAX_RUNTIME=00:00:05
make findings
make site            # into .obj/site
make check           # tests, lint, types
```

`checkers.toml` lists the checkers. The `Makefile` pins FuzzTLA, which pins TLC and
each checker's revision.

This project is pre-1.0, so its result format can change.
