# TLA⁺ Arena

Website: [tlaplus-arena.julin.ai](https://tlaplus-arena.julin.ai)

TLA⁺ Arena is an automated, reproducible evaluation harness and report generator for TLA⁺ model checkers.
It evaluates every supported TLA+ checkers on identical inputs across independent dimensions rather than collapsing results into a single score.

Note: This arena is WIP and a prototype. If you have built your own TLA+ model checker and want to join, please onboard to <https://github.com/tlaplus/fuzztla/> first. :)

## Disclosure

The arena's author, Ju Lin ([soasme](https://github.com/soasme)), also writes [Manyan](https://github.com/soasme/manyan), one of the checkers measured here. Nobody else has reproduced Manyan's numbers yet. A third-party reproduction is wanted: see [Running it yourself](docs/methodology.md#running-it-yourself), and report what you find in an issue.

## Evaluation Tracks

- **Conformance**: Automated testing via [FuzzTLA](https://github.com/tlaplus/fuzztla) across three separately reported techniques: differential property-based testing (PBT), graph-based ground-truth testing (GBT), and metamorphic testing (MT), a self-consistency check. No checker is treated as an oracle; disagreements remain disputes until settled against TLA⁺ semantics by a FuzzTLA finding. Missed violations, false violations, unsupported inputs, crashes, and timeouts are accounted for in the compared denominator, while modules where TLC could not run are reported apart as excluded; each campaign records a content-addressed `corpus_id` and per-construct coverage profile.
- **Coverage**: Language-fragment support measured by 46 targeted feature tests in [`features/`](features/manifest.toml) (language constructs, standard and community modules, temporal properties and fairness, and configuration directives), reported alongside practical specification completion rates and conformance unsupported shares.
- **Real Specifications**: Exhaustive-search models from [tlaplus/Examples](https://github.com/tlaplus/Examples), compared against recorded manifests for verdict and distinct-state agreement. Checkers with multi-worker support are also checked at 4 workers for parity against single-worker runs.
- **Repeatability**: every real-spec model, and the specs of tlaplus/tlaplus#1569, 20 times each at 1, 4, and 8 workers: the share of runs that give the usual 1-worker verdict and distinct states.
- **Performance**: CPU time, wall-clock time, median peak resident memory, search depth, states generated, distinct states, and exploration throughput (`generated/min`, `distinct/min`), computed over the shared subset of models solved by every timed checker. Every checker takes turns on each model on one runner for three rounds, over jobs that each time a third of the models; the site shows the range and marks ties. Exhaustive verification and counterexample discovery are reported separately.
- **Findings**: Confirmed defects filed in FuzzTLA's `findings/` catalog, tracked by open and closed status per checker.

Detailed metric definitions, outcome classifications, and procedures for joining or appealing results are specified in [`docs/methodology.md`](docs/methodology.md). To add a checker, add specs to a corpus, or report a problem, read [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Reproducibility and Automation

- **Pinned revisions**: [`checkers.toml`](checkers.toml) declares each checker's build target, FuzzTLA preset, command line, and findings labels. The `fuzztla` git submodule (tracked by Dependabot) pins FuzzTLA, which in turn pins every checker's revision and build recipe. `tlaplus/Examples` is pinned by commit in [`corpora/examples.toml`](corpora/examples.toml), and TLAPS standard modules and `CommunityModules` by commit or SHA-256 digest in [`Makefile`](Makefile).
- **Published provenance**: All published numbers are produced by weekly or manually dispatched GitHub Actions runs ([`.github/workflows/arena.yml`](.github/workflows/arena.yml)); the weekly run measures only [what changed](docs/methodology.md#when-it-runs). The generated static site and raw JSON result files are published together to the `gh-pages` branch, with links from each page to its commit and workflow run.

## Local Execution

### Prerequisites

- JDK 25 and Maven (to build FuzzTLA and run TLC)
- [uv](https://docs.astral.sh/uv/) (Python 3.12+)
- The build toolchain required by the target checker (C compiler, Cargo, Zig, or LLVM/`lld`)

### Commands

```sh
make conformance CHECKER=manyan ENTRIES=1000   # Differential PBT campaign
make gbt CHECKER=manyan ENTRIES=500            # Graph-based oracle campaign
make mt CHECKER=manyan ENTRIES=500             # Metamorphic campaign
make coverage CHECKER=manyan                   # Targeted feature suite
make examples CHECKER=manyan MAX_RUNTIME=00:00:05
make multiworker CHECKER=manyan WORKERS=4 MAX_RUNTIME=00:00:05
make timing                                    # Time the checkers results/examples lets it
make scaling CHECKERS="manyan tlc"             # Fixed models at 1, 2, 4 workers
make repeatability CHECKER=manyan              # Every model 20 times at 1, 4, 8 workers (hours)
make findings                                  # Aggregate FuzzTLA findings
make site                                      # Build static site into .obj/site
make check                                     # Run pytest, ruff, and pyright
```

Set `FUZZTLA=/path/to/fuzztla` to use an existing local FuzzTLA checkout instead of cloning the pinned submodule revision.

## Repository Layout

| Path | Description |
| --- | --- |
| [`checkers.toml`](checkers.toml) | Registry of checkers, commands, presets, and findings labels |
| [`fuzztla`](.gitmodules) | Git submodule pinning `tlaplus/fuzztla` |
| [`corpora/`](corpora/) | Public specs pinned at commits: the models checked and the result each should give |
| [`features/`](features/manifest.toml) | Targeted TLA⁺ feature coverage specifications and manifest |
| [`src/arena/`](src/arena/) | Runners (`fuzz.py`, `kinds.py`, `corpus.py`, `examples.py`, `coverage.py`, `timing.py`, `findings.py`), aggregation (`report.py`), and site generator (`site.py`) |
| [`tests/`](tests/) | Unit tests for outcome classification, runners, aggregation, and site rendering |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | How to add a checker, add a corpus or models, and report a problem |
| [`docs/methodology.md`](docs/methodology.md) | Evaluation methodology, joining instructions, and appeals process |
| [`docs/roadmap.md`](docs/roadmap.md) | Planned improvements, including private held-out datasets and scaling tracks |
| [`CHANGELOG.md`](CHANGELOG.md) | Chronological summary of major changes |

## Stability and License

This project is pre-1.0; result schemas, CLI options, and site structure may change without notice. Released under the MIT License (see [`pyproject.toml`](pyproject.toml)).

## References

* <https://github.com/tlaplus/fuzztla/issues/435>: @lemmy had initiated the discussion to create such a space for TLA+ MC.
