# Roadmap

Planned improvements to TLA⁺ Arena across correctness, coverage, performance,
and benchmark integrity.

## Private held-out dataset

Public benchmarks (`tlaplus/Examples` and fixed FuzzTLA seeds) are necessary for
reproducibility, but any fixed public suite can be overfitted or gamed to climb
the rankings.

- Maintain a **private held-out dataset** of practical TLA⁺ specifications and
  rotating FuzzTLA campaign seeds outside the public repository, evaluated in CI
  alongside the public tracks.
- Report public and held-out results separately so regressions or overfitting to
  public benchmarks become visible immediately.
- When a confirmed defect is found on a held-out specification, disclose a
  minimal reproducible counterexample to the checker's maintainers through the
  appeals and findings workflow before rotating the spec out of the private set.

## Scaling experiments

- **Model scalability**: sweep model-size parameters under fixed hardware and
  resource limits to report the largest solvable workload per checker.
- **CPU scalability**: vary worker and core counts with fixed models and memory
  budgets to measure parallel scaling alongside multi-worker correctness parity.
- **Memory scalability**: evaluate the largest solvable workloads under distinct
  resident-memory caps.

## Corpus diversity and versioning

- Publish versioned, immutable shared corpora across PBT, GBT, and MT tracks so
  releases can be compared longitudinally on identical inputs.
- Expand FuzzTLA generator configurations to cover underrepresented TLA⁺
  constructs, deeper state spaces, and nested operator combinations.

## Dedicated compute

- Move large-scale and latency-sensitive performance runs from shared
  GitHub-hosted runners to dedicated, low-noise hardware (such as CloudLab or
  dedicated cloud instances) for tighter runtime and memory repeatability.

## Checker and feature coverage

- Onboard additional TLA⁺ checkers through FuzzTLA build recipes as they become
  available.
- Expand the targeted feature coverage suite in `features/` to cover additional
  standard modules, temporal and liveness edge cases, and TLC configuration
  directives.
