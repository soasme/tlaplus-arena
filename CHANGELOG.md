# Changelog

## 2027-01-02

- Measure Manyan with `-jit` as its own checker, `Manyan (JIT)`, beside Manyan, from the same release. `make bump` moves both.
- Show WarpSpec as `WarpSpec (CPU)`: the runners have no GPU, so it runs its CPU mode.

## 2027-01-01

- Measure Manyan v0.40.2, from its release.
- Measure Manyan v0.39.2, from its release.
- Show a release-pinned checker's version before its commit, such as `0.39.2 (75df402)`, everywhere the site shows a revision. The version comes from the archive name, else the release's tag.
- Add CONTRIBUTING.md and issue forms for a wrong result, a dispute and a site bug.
- Every list on the site has one order: checkers by rank then name, models by name, versions newest first, ties by name.
- Add `make bump CHECKER=manyan`, which pins a checker to its repository's latest release.

## 2026-12-31

- The front page counts each checker's results on specs with a temporal property in their own table.
- TLC checks each checker's liveness counterexample, and one that is not a counterexample is `bad trace`.
- Compare the location TLC gives for a property it cannot name.
- Add five liveness features: invariant against liveness order, `TRUE` and `ENABLED` in fairness, `SYMMETRY`, and a violated `[][A]_v`.
- A violation of another invariant or property than TLC's, with the same exit status, is `kind differs`.
- `compare` takes a `base` build, and sets both builds' `-jit` runs side by side per model.
- Measure sTLA+ v1.34.0, from its release.
- CI caches the library jars, and takes mailapi from a mirror when Maven Central refuses it.

## 2026-12-30

- `compare` counts a check's CPU time by its cgroup, so a compiler `-comp` stops still counts.
- Add a `compare` workflow that times a Manyan commit with and without `-comp` beside ttla, publishing nothing.
- Repeatability and the multi-worker comparison count a model whose spec `ASSUME`s the worker count, as `DieHard/MCDieHardest` does, with 1 worker only.
- Measure Manyan v0.38.2, from its release; the results with v0.38.0 stay at tag [results-manyan-0.38.0](https://github.com/soasme/tlaplus-arena/tree/results-manyan-0.38.0).

## 2026-12-29

- Measure Manyan v0.38.0, from its release; the results with v0.37.5 stay at tag [results-manyan-0.37.5](https://github.com/soasme/tlaplus-arena/tree/results-manyan-0.37.5).
- Add a Report page, and time every checker: those under 90% beside TLC, and scaling in one job per model.
- Measure Manyan v0.37.5, from its release.
- Split timing over three jobs by model, so that it gets three rounds again.
- Measure in the weekly run only what changed since the published results, and repeatability only for a checker whose revision did.
- Say on the Report page why Apalache has no time, and that bboxy450-tlc is not runnable.

## 2026-12-28

- Break ties in the rank by PBT agreement, then by fewer PBT disputes.
- Pin FuzzTLA `76d933b9` (tlaplus/fuzztla#725), for ttla v0.18.0.
- Keep what a slow checker's real-specs run finished when its time runs out, and say how far it got.
- Measure 18 more checkers, from tlaplus-mc-standalone 20261227.1's builds, on the real specs, feature coverage and timing.
- Measure Manyan v0.37.0, from its release.
- Count a spec that dive, diodor, Apalache or tlac says it does not check as unsupported, not as an error.
- Stop the timing and scaling runs after the last round that fits in five hours.
- Say on a checker's page why it has no results, or what its numbers do not show.
- Give a checker that is not timed each model's one run on its page.
- Add `measure` to the workflow's `tracks` input, to run every track but repeatability and the corpus.

## 2026-12-27

- List every checker in the Conformance tables, saying which have no FuzzTLA run yet.
- Deploy the site without waiting for a measurement run, which now renders with the latest `main` and cannot overwrite a newer publish.
- Give each checker that mc-standalone builds a page with its performance, feature coverage, conformance with TLC and FuzzTLA report.
- Add a `tracks` input to the workflow, to run repeatability or the corpus on their own.
- Pin TLC to one `tla2tools` snapshot (`cc8aa01`) and name it in every result file; each build had taken the newest.
- Count a spec that WarpSpec `fef03c7` declines, worded `unsupported:`, as unsupported, not as an error. The conformance, GBT, MT, real-specs and multiworker tracks had counted it as a dispute.
- Say on the performance page which checkers were timed at another revision than their other results.

## 2026-12-26

- Add two more corpus tiers, `consensus` and `cloud` (#29). None of their results is published yet.
- Add `python -m arena.discover`, which lists repositories that could join a corpus tier (#29).
- Time the corpus tiers with every checker taking turns on one runner, and show the times on the Corpus page (#29).
- Measure the corpus tiers in CI and show them on a Corpus page, each model with its own time limit (#29).
- Add two corpus tiers, `replication` and `transactions`, and `make corpus` to check one (#29). None of their results is published yet.
- List the real-specs models in `corpora/examples.toml`, with their commit, license and recorded results, as the first tier of a corpus (#29). The models and results are unchanged.
- Pin FuzzTLA `8bac4e31` (tlaplus/fuzztla#723), for Manyan v0.36.1 and IronTLA v1.3.1.
- Add a repeatability track: every real-spec model, and the two specs of tlaplus/tlaplus#1569 (also feature tests), 20 times at 1, 4 and 8 workers, with the share of runs that give the usual 1-worker result.
- Restore tiger-tla (`ttla`) after upgrading its license to `MITNC-1.1` (#20) and pin FuzzTLA `fd75dc48` (`ttla` `9071acf`, 0 open findings).

## 2026-12-25

- Say on the overview that TLC's seeds are fixed from the run of 2026-12-26, and mark WarpSpec's results as unstable (#21).
- Run TLC with `-fp 0 -seed 0` in every track, so that two runs of one input use the same fingerprint polynomial and random seed.
- Run the arena's jobs one matrix after another, six at a time, so that a run holds at most six runners.
- Drop tiger-tla (`ttla`) from every track and page: its license excludes the tools that maintain this arena.
- Pin FuzzTLA `b7b4710c`: new tla-rs, everystate, tlx, WarpSpec and IronTLA (v1.1.1) revisions. tla-rs now exits with TLC's statuses, so its error kinds are compared, GBT runs it and it is ranked.

## 2026-12-24

- Pin FuzzTLA 6197d213, which moves Manyan to v0.35.0. It is measured from the next full run.
- Count a decline as agreeing where TLC rejects the input. A parse error on input TLC parses stays `unsupported`.

## 2026-12-23

- Count exit 75 and 255 as one kind, an evaluation error, and 150 and 151 as one where both tools report the same constant `FALSE` invariant. List those pairs on the conformance page.
- Count a spec WarpSpec declines as unsupported.
- Say what exit 255 against 75 means beside the exit status pairs, and explain tlx's kind differences in the methodology.
- Compare violation and error kinds in GBT and MT as in PBT, and show each checker's most frequent exit status pairs behind `kind differs`.
- Call the rank column "disagrees with TLC: missed / false violation", take a count off only for a finding against TLC, and say why tla-rs is not ranked.
- Say that PBT agreement covers the kind of violation or error, and record both exit statuses in dispute samples.
- Label metamorphic testing as a self-consistency check.
- Rank checkers by missed and false violations on PBT and GBT, then by the share of unsupported and failed modules, and show ties as ties.
- Rerun TLC and the checker where a PBT module fails in both, to compare the kinds of their violations and errors.
- Count exit 255 as an error, not a crash, and compare GBT and MT with TLC where FuzzTLA judges nothing.
- Compare the kind of a violation or a rejection, not only that there is one: a different exit status is the new `kind differs` outcome.
- Disclose that the arena's author also writes Manyan, and ask for a third-party reproduction.
- Generate the PBT, GBT, and MT corpora from a new seed each run, record it, and repeat a campaign with `SEED`.
- Stop running GBT for tla-rs, which FuzzTLA refuses, so that a full arena run can pass.
- Time every checker on one runner, taking turns for three rounds, show the range of each number, and mark overlapping ranges as ties.
- Replace the CPU scaling speedups with wall-clock times at 1, 2, and 4 workers, timed the same way. The arena no longer claims a speedup.
- Show what each checker gave on the modules PBT leaves out because TLC crashed or timed out.
- Pin FuzzTLA `186af4ee`: Manyan v0.33.1, IronTLA v1.0.11, everystate v0.4.13, tlx `97da948` (after v0.3.3), and tla-rs `ddadc76`. Manyan v0.33.2 and `ttla` v0.16.0 are released but not pinned by FuzzTLA yet.

## 2026-12-21

- Leave `ewd840/EWD840_json` out of the real-specs track for every checker, because it uses `TLCExt!Trace`, which TLC removed, and list the left-out models with their reasons on the Overview and Real specs pages.
- Fix the `RealTime` feature specs so they use `RealTime`'s own `now`, record TLC's real error on `RTnow`, and add a duplicate-declaration spec (44 in total).
- Grow the feature suite from 22 to 43 specs: `ALIAS`, `POSTCONDITION`, default deadlock, `ACTION_CONSTRAINT` with `VIEW`, model values, `WF` and `SF` limits, `[]<>`, `<>[]`, leads-to under stuttering, `TLCExt`, `Randomization`, `RealTime`, and `Json`.
- Add a provisional CPU scaling track: six fixed models at 1, 2, 4, and 8 workers per checker, with speedup charts on the Performance page.

## 2026-12-20

- Pin TLC to the top of the Overview table with footnoted PBT baseline cells (`100.0%*`, `0*`, `0*`), and add [`docs/roadmap.md`](docs/roadmap.md) with a private held-out dataset plan to prevent benchmark gaming.
- Apply semantic chart colors for outcomes, findings, `tlaplus/Examples` completion, and ranked performance metrics.

## 2026-12-19

- Surface PBT conformance agreement, failures, disputes, robustness charts, and metric caveats on the Overview page, and stop attributing other checkers' unresolved disputes to TLC.
- Exclude TLC-excluded modules from conformance agreement shares, `per_1k` rates, and segmented bars while keeping `Total`, `Excluded`, and `Compared` in the tables.
- Rewrite `README.md` in a formal technical style.

## 2026-12-18

- Add a multi-worker correctness check (4 workers) and report verdict and state-count parity against single-worker runs.
- Add a Coverage page with 22 targeted TLA⁺ feature tests, practical specification coverage, and unsupported rates.
- Add GBT (graph-based) and MT (metamorphic) conformance tracks alongside differential PBT, reported separately.
- Record and verify a shared `corpus_id` hash across checkers for every conformance track.
- Record and show TLA⁺ construct coverage and per-construct unsupported counts on the Conformance page.
- Include excluded modules in the conformance denominator and show them explicitly in charts and tables.
- Split violation disputes into missed violations and false violations.
- Separate exhaustive verification from counterexample discovery on the Performance page.
- Document how checker authors can appeal findings and arena results in `docs/methodology.md`.

## 2026-12-17

- Pin FuzzTLA `f6e81f63`, enable IronTLA (with LLVM/lld CI setup), link `tla-rs` findings, and read checker revisions from FuzzTLA `VERSION` files.

## 2026-12-16

- Show max depth, states generated, distinct states, generated/min, and distinct/min on the Performance page, and mark tools that do not expose them.
- Track FuzzTLA as the `fuzztla` git submodule with daily Dependabot pull requests.

## 2026-12-15

- Pin FuzzTLA `79b72755` (`ttla` v0.12.1, `tlx` v0.3.0, Manyan v0.27.0, `everystate`, `tla-rs`), bump Zig to 0.17.1, and link `ttla` findings.

## 2026-12-14

- Rename the project to TLA⁺ Arena and serve the site at `tlaplus-arena.julin.ai`.
- Time only checkers that solve at least 90% of `tlaplus/Examples` models, and move design principles into `docs/methodology.md`.

## 2026-12-11 – 2026-12-13

- Launch the initial site with Conformance, Real specs, Performance, Findings, and Methodology tracks.
- Measure CPU time, wall time, and peak memory on shared solved models with an 8 GB resident-memory cap per run, and share the FuzzTLA build artifact across CI jobs.
