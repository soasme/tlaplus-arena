# Methodology

The arena answers one question per track, for every TLA⁺ model checker
that claims to be compatible with TLC: where does it disagree with other
checkers and who is right, which TLA⁺ does it support, and how fast is it? It follows
[tlaplus/fuzztla#435](https://github.com/tlaplus/fuzztla/issues/435).

It is an arena, not a leaderboard: an in-depth analysis of each checker, not
a contest. Its goal is a checker that is sound, and then fast. So conformance
comes before performance. Checkers are ranked by their missed and false
violations, then by the modules they cannot check, then by their agreement with
TLC, and a checker is timed only
on the models where it reaches the recorded result, and only once it reaches it
on nearly all of them: a fast checker that misses states or verdicts is not fast
at anything. Every number links to the
result it comes from, and a run that fails to its output, so that a checker's
maintainers can take it further.

GitHub Actions produces every published number. The workflow runs each week
and on demand, and publishes the site and its raw results (`results/`) to
the `gh-pages` branch. The result files keep the revision, date and machine of
each run, and the CI run that measured it. Every page names the commit and the
CI run that built it, and links the raw results.

## Who runs the arena

Ju Lin (soasme) writes the arena and also writes
[Manyan](https://github.com/soasme/manyan), one of the checkers it measures.
The harness, the feature specs and the real specs are public and fixed, so
Manyan could be tuned to them. Nobody else has reproduced Manyan's numbers
yet, and a third-party reproduction is wanted (see
[Running it yourself](#running-it-yourself)).

## Pins

The arena pins one commit of
[FuzzTLA](https://github.com/tlaplus/fuzztla) as the `fuzztla`
git submodule. That commit pins
the revision of every checker, and builds each one. To move a
checker to a new revision, move its pin in FuzzTLA, then move FuzzTLA's pin
here. Every track runs the same TLC. FuzzTLA's build asks for the newest
`tla2tools` snapshot, so the `Makefile` pins one, with its SHA-256, and each
result file names the TLC commit it was made with, in `tlc`; results made
before this pin do not all name one, and their builds differ. `tlc-pin.yml`
opens an issue each week that there is a newer snapshot. tlaplus/Examples, its
TLAPS modules, and the CommunityModules release are pinned in the `Makefile`.

FuzzTLA does not build every checker the arena measures. Where a checker's table
in `checkers.toml` has a `url`, the arena fetches that release archive instead,
checks it against the table's SHA-256, names the table's commit as the
revision, and the version in the archive name `<id>-<version>-linux-x86_64.tar.gz` (else the release's tag), without a leading `v`, which the site shows before the commit: [tlaplus-mc-standalone](https://github.com/soasme/tlaplus-mc-standalone)'s
`linux-x86_64` builds for the checkers FuzzTLA does not pin, and Manyan's and
sTLA+'s own releases. These are release builds, made by their publishers with
their own compiler settings, while FuzzTLA builds the others from source, so
part of a difference in speed can be the build. `make bump CHECKER=manyan` moves a
checker that comes as a release of its own repository to that repository's latest release,
and every checker pinned to the same release with it.

Manyan is measured twice, from one release binary: as `Manyan`, with its default engine,
and as `Manyan (JIT)`, run with `-jit`, its opt-in compiled engine. The two tables are pinned
to the same release, and the conformance track runs both by the same preset, the second with `-jit`
added. A finding that both hit is labelled `manyan`; one that only `-jit` hits is labelled `manyan-jit`.

WarpSpec is shown as `WarpSpec (CPU)`: the runners have no GPU, so it runs with
`--cpu`, and what the arena measures is its CPU mode. Its id stays `warpspec`.

## Checkers

The arena measures the checkers of `checkers.toml` that have a command line.
The FuzzTLA campaigns (PBT, GBT, MT) run a checker by its FuzzTLA preset, so a
checker without one has no FuzzTLA results.
Each checker has a page, measured or not. Its per-model distinct states per
second are the distinct states over the wall-clock seconds, for models that pass
only: a search that stops at a counterexample covers a share of the states that
depends on its order.

## No oracle

No checker is an oracle. Where two results differ,
the arena does not decide who is right; it records a **dispute**, named
for what differs. A dispute is a defect of a checker only when it is judged
against TLA⁺'s semantics and FuzzTLA files a
[finding](../findings/index.html) against that checker. A finding against TLC
counts against TLC.

## TLC's seeds

Every run of TLC, in every track, gets `-fp 0 -seed 0`: the fingerprint
polynomial and the seed of the operators that draw random values. TLC otherwise
picks both itself, and a result can then differ between two runs of the same
input.

## Outcomes

Both correctness tracks compare two results: TLC's and the checker's in a
conformance campaign, or the checker's and the result tlaplus/Examples records
for a model. A verdict comes from the exit status, as TLC defines it: 0 pass,
10 to 14 a violation, 150 and 151 a spec or configuration that cannot be
parsed, and any other status an error. A signal is a crash. Two violations, or
two rejections, agree only when they are of the same kind: the same exit status,
so an invariant violation (12) is not a liveness violation (13), and a parse
error (150) is not an evaluation error. Three rules say where different statuses or
a generic one mean something else:

1. **75 and 255 are one kind, an evaluation error.** Both mean that evaluation
   stopped on an error, and 255 is often the path TLC's Java exceptions take.
   Counting them apart would penalise a checker for not copying TLC's internals.
   150 and 151 are one kind only where both tools report the same error: an
   invariant that is constantly `FALSE`, which TLC calls a configuration error
   (151). The conformance page lists the status pairs that agree under these
   rules, for information.
2. **A spec can be declined.** WarpSpec exits 1 with a line that starts
   `unsupported:` (`warpspec: interpreter declined` before `fef03c7`) for a spec
   it does not check. The arena needs both, on every track: exit 1 alone is an
   error, and WarpSpec also prints such a message where it goes on to exit 255
   with an error.
   Others say so in their own words, each with its own status, and are
   unsupported only with that status: AemiFormal's `lex error` or `parse error`
   (1), tla-mc's `is not supported` (2), a line starting `unsupported:` from dive
   and diodor (3), tlac's `refused` (4), and Apalache's `type input error:` for a
   spec without type annotations (255).
3. **Where TLC rejects the input, a checker that declines it agrees.** A
   decline has no kind to compare. A declined spec is `unsupported` only where
   TLC gives a verdict, a pass or a violation. A parse error is not a decline: a
   checker that cannot parse input TLC parses lacks the syntax, and that is
   `unsupported` whatever TLC then does with the input.

Two violations of one status must also break the same thing, where both outputs
name it in TLC's words: `Invariant X is violated`, `Action property X is
violated`, `Temporal property X was violated`, `Property X is violated by the
initial state`. The names are compared as a set, as TLC lists several in
`Temporal properties A and B were violated`, and a different set is
`kind differs`. A property written out in place TLC names by its location,
`line 28, col 17 to line 28, col 29 of module abstract`, and that location is
compared the same way, with a checker that gives a location too: a checker that
gives a name instead may mean the same property. Nothing is compared where
either side says neither: a checker that words it otherwise, or TLC's
`Temporal properties were violated`. The recorded result's names are TLC's, in
the manifests of `features/` and `corpora/`, which include the real-specs
track's; the repeatability track keeps none. A different name is not
by itself a defect: where one spec breaks several things, TLA⁺ does not say
which a checker reports first.

Where a checker reports the recorded liveness violation (13) and prints a lasso
in TLC's form, TLC judges the lasso itself (`src/arena/lasso.py`): the states,
taken in order and round the loop for ever, must satisfy the model's own
specification, fairness included, and must break a property of its
configuration. A lasso that does not is `bad trace`. It is judged for validity,
not compared with TLC's, so a longer or another counterexample passes. Not
judged: output without a lasso in TLC's form; the trace of an action property or
an invariant, which has no loop; a configuration with `VIEW` or `SYMMETRY`,
where a loop can close only up to the view or a permutation, TLC's own too, or
with `ALIAS`, under which a trace need not show the variables; and the
conformance tracks, which FuzzTLA runs. Where TLC cannot read the trace as TLA⁺,
it stays unjudged, and the run records that.

FuzzTLA records exit 255,
TLC's status for a general error, as a crash; the arena reads the crash report
and counts it as an error. A stack overflow stays a crash. The expected status of a
real spec is 12 for a recorded safety failure and 13 for a liveness failure, and
`features/manifest.toml` records each feature's. A checker with
`errors = "nonzero"` has exit statuses that are not TLC's, so its kinds are not
compared.

FuzzTLA records that a checker finds a violation, not which, and one code for
every evaluation error. So in PBT, GBT and MT, wherever TLC and the checker both
find a violation or both reject a module, the arena runs TLC's command line and the
checker again on the files FuzzTLA writes for it (`src/arena/kinds.py`) and
compares the exit statuses and names. A rerun that does not give the campaign's verdict
leaves the kind unknown: such a module is judged on the statuses FuzzTLA
recorded, which mostly agree, and the conformance page says how many there are.
In GBT and MT, a different kind is `kind differs` even where FuzzTLA's oracle
passes the module, since the oracle does not judge kinds. The conformance page
lists each checker's most frequent pairs of exit statuses.

When the checker
prints TLC's statistics line (`N states generated, M distinct states found`),
the distinct-state count is compared too.

| Outcome | Group | Means |
|---|---|---|
| agree | agree | the same verdict; for two passes, the same distinct states; or a decline where TLC rejects |
| unsupported | unsupported | the checker cannot parse a spec TLC parses, or declines one TLC gives a verdict on |
| crash, timeout, out of memory | failed | the checker dies, runs out of time, or holds more memory than a run is allowed |
| unconfirmed | failed | the checker exits 1 for every failure (`errors = "nonzero"`), where the other side finds a violation |
| missed violation | disputed | the checker passes where the other side finds a violation |
| false violation | disputed | the checker finds a violation where the other side passes |
| error disputed | disputed | one side reports an error, the other does not |
| kind differs | disputed | both find a violation or both reject, with different kinds |
| bad trace | disputed | a liveness violation as recorded, with a counterexample that TLC rejects |
| state count | disputed | both pass, with different numbers of distinct states |

Unsupported features are counted apart from disputes.

## Settling disputes

FuzzTLA's triager (`script/triager.py`) matches each disagreement of a
campaign with the document that explains it, and the arena reads its
answer:

| Judgment | The triager names |
|---|---|
| checker defect | a finding labelled with the checker |
| TLC defect | a finding labelled `tlc` or `sany` |
| documented difference | a conformance document: TLA⁺ leaves the result open, or the tools knowingly differ |
| unresolved | nothing yet: `NEW`, `STATE_COUNT`, or a finding against another tool |

## Ranking

No checker is an oracle. The ranking uses disagreement with TLC as provisional
evidence. A finding settles a dispute, and a settled finding where TLC is wrong
removes the count from the checker.

The overview ranks checkers by four numbers, each breaking the ties of those
before it. The first two are pooled over PBT and GBT:

1. **Missed and false violations**, as a count, shown as "disagrees with TLC:
   missed / false violation". A checker that passes where TLC finds a violation,
   or finds one where TLC passes, ranks below one that does not, whatever else
   they do. GBT also counts a disagreement with the graph's known answer. These
   count before anyone has judged them, so a checker's rank does not wait for a
   finding to be filed, and none of them is a settled defect. A finding against
   TLC (the `TLC defect` judgment) takes one out, from the campaign measured
   after the finding, since the triager judges each campaign as it runs. A
   documented difference does not.
2. **The share of compared modules the checker cannot check**: `unsupported`,
   `crash`, `timeout`, `out of memory` and `unconfirmed`, to 0.01%.

3. **Agree (PBT)**: the share of compared PBT modules where the checker agrees
   with TLC, to 0.1%. Higher ranks better.
4. **Disputed (PBT)**: the compared PBT modules with `error disputed`, `kind
   differs`, `state count` or a violation dispute, as a count. Fewer ranks
   better.

The last two are PBT alone, as the overview's columns of those names show them.
A dispute a finding settles for the checker leaves the first key, and still
counts in the last two. Checkers equal on all four share a place (`2=`), and are
listed by name. MT is left out: it compares a checker with itself. A checker
is not ranked if it lacks a result on PBT or GBT for the same corpus as most, so
that every ranked number covers the same modules: a checker that exits 1 for
every failure, which GBT cannot run, or one whose job failed.

TLC is the reference of PBT, so it is pinned at the top and not ranked: by
construction its PBT cells show `100.0%*` agreement and `0*` violations,
failures and disputes, while modules where TLC crashed or timed out are excluded
and reported on the Conformance page. TLC's `Defects / 1k` counts only disputes
settled against TLC across every campaign (not other checkers' unresolved
disputes). Open findings accumulate over FuzzTLA's history, so checkers fuzzed
longer have more filed findings than recently added ones. An unresolved dispute
is a question for a person, not a defect: judging it against TLA⁺'s semantics,
and filing the finding, is how it becomes one.

## Conformance

FuzzTLA evaluates checkers with three complementary techniques, reported
separately:

- **PBT (differential conformance)**: generates random TLA⁺ modules and checks
  each one with TLC and with the checker, which FuzzTLA runs as its
  [generic checker](https://github.com/tlaplus/fuzztla/blob/main/docs/manual/generic-checker.md).
- **GBT (graph-based testing)**: generates state-graph modules with known
  ground-truth expected verdicts, testing checkers directly against
  FuzzTLA's graph oracle. FuzzTLA does not run it for a checker that exits 1
  for every failure (`errors = "nonzero"`): such a checker cannot report a
  counterexample.
- **MT (metamorphic testing)**, a self-consistency check: applies proven
  semantic rewrites and checks whether each checker gives the same result for a
  module and its rewrite. A checker that is consistently wrong passes it, so it
  does not count in the rank.

GBT and MT also run TLC on the same modules. A generated graph module can raise
an evaluation error, such as `Head` of an empty sequence, and most do. The graph
oracle accepts an error, so those modules test that a checker reports it, and
the comparison with TLC tests which error. TLC
exits 75 on most of them, and 255 on some. FuzzTLA records 255 as a crash and
judges nothing, so the arena compares the checker's result with TLC's there.
That is why Manyan and everystate both showed 47 GBT "crashes" on 2026-12-21:
both exit 255 where TLC does, on the same corpus.

Each checker gets its own corpus with the same settings, so each sees the same
stream of modules:

- one seed for the whole run, a new one each run, so that the generated corpus
  cannot be tuned to. A run of only some checkers reuses the published seed;
- no mutation feedback (`feedback_ratio = 0`): what is generated does not depend
  on the verdicts;
- no known-defect quarantine: every checker is judged on every module, even the
  modules that would hit a defect already filed;
- modules extend neither `Apalache` nor `Variants`, which TLC reads and most
  checkers do not;
- the checker's own preset from FuzzTLA otherwise, with its arguments and its
  `fairness` setting.

Each campaign records its seed and a content-addressed `corpus_id` (the SHA-256
prefix of its sorted module hashes), and the conformance page shows both, so it
says when checkers did not run on the same corpus. A checker whose job failed
keeps its older results, with their older seed. TLC's own GBT and MT campaigns
run no generic checker, so FuzzTLA's preset does not shape their corpus, and it
differs from the others'.

To repeat a campaign, check out the commit that published it and pass the seed
of its result file, with the CPU count of its machine (FuzzTLA's corpus depends
on it):

```sh
make conformance CHECKER=manyan SEED=20261211 MAX_CPUS=4
```

The `corpus_id` it records should equal the published one.

The feature specs and the real specs do not change from run to run.

Every generated module is accounted for in the conformance tables (`Total`,
`Excluded`, and `Compared`), where `Total = Compared + Excluded`:

- `Compared` holds every module checked by both sides (or judged by the oracle
  in GBT and MT), including every checker's own crashes, timeouts, out-of-memory
  failures, unsupported inputs, and disputes. Agreement shares, `per_1k` rates,
  and the segmented bars use `Compared` as the denominator.
- `Excluded` holds modules where TLC crashed or timed out, or where only one
  side produced a record. In other words, PBT drops modules where TLC itself
  crashes (a signal or a stack overflow), runs out of memory or times out, and
  GBT and MT drop them too. The conformance page
  counts them. Because there is nothing to compare against, excluded
  modules are reported in the table and prose only and are omitted from the
  agreement bar and shares so TLC's failures do not lower another checker's
  conformance percentage. In PBT the conformance page still shows what each
  checker gave on the modules TLC gave no verdict on, as information that no
  share, rate or ranking counts.

When FuzzTLA's exported
database includes expression-construct counts, the conformance page also
reports which TLA⁺ constructs appear in the generated corpus and how many
modules using each construct each checker marked unsupported. The checker pages
list up to three modules for each kind of disagreement, each with its full text
and judgment, so that anyone can reproduce and judge it.

## Coverage

Coverage of TLC's supported TLA⁺ fragment is measured in two ways:

- **Feature coverage**: targeted specs in `features/`, each testing one thing:
  language constructs, standard modules (`Integers`, `Sequences`, `FiniteSets`,
  `Bags`, `TLC`, `TLCExt`, `Randomization`, `RealTime`), the community `Json`
  module, temporal properties and fairness (`<>`, `[]<>`, `<>[]`, `~>`,
  `[][A]_v`, `WF`, `SF`, and their failures under stuttering; also a fairness
  condition with `ENABLED` or a `TRUE` conjunct, a model whose invariant fails
  after its liveness property is already false, where TLC reports the
  invariant, and liveness under `SYMMETRY`, where TLC itself warns that it may
  miss violations), and
  configuration options (`CONSTANT` model values, `CONSTRAINT`,
  `ACTION_CONSTRAINT`, `SYMMETRY`, `VIEW`, `ALIAS`, `POSTCONDITION`,
  `CHECK_DEADLOCK`). A spec expects a pass, a violation, an error, or an
  unsupported spec, as TLC gives it, and the distinct states of a pass. Each spec is
  checked with the same runner and outcome classification as the real-specs
  track.
- **Temporal properties**, a row per checker on the front page: the feature
  specs and the `tlaplus/Examples` models whose configuration lists a
  `PROPERTY`, counted from those two tracks' outcomes, so a checker that is fast
  but wrong on liveness shows it. A recorded result is TLC's, and a disputed one
  is not yet a defect.
- **Practical coverage**: the share of `tlaplus/Examples` models each checker
  completes with the recorded result, paired with its unsupported share on
  FuzzTLA conformance modules.

## Real specs

Every model of [tlaplus/Examples](https://github.com/tlaplus/Examples) whose
manifest records an exhaustive search, its result, and a runtime of at most
one minute on Examples' CI. `corpora/examples.toml` lists them, with the commit
they are pinned at, its license, and the result Examples records for each.
Models that need TLC's action composition flag are left out, and so are the
models it excludes, each with its reason:
one needs a setup Examples' CI gives it, such as a trace file another workflow
writes, and `ewd840/EWD840_json` uses `TLCExt!Trace`, which TLC removed in
3ebc60ced, so the recorded result is one TLC no longer reaches. The site lists
them with the TLC revision. Each
checker is compared with the result the manifest records, and
the distinct states when it records them. That result is what the spec's
authors expect and what TLC reached in Examples' CI, so a difference is a
dispute, not a verdict on either side. Each checker runs in a
job of its own. Each model runs with one
worker, killed after 300 seconds or once its processes hold more than 8 GB
of resident memory, half of a hosted runner's, so that one run cannot take the
runner and the checker's other results down with it. The memory cap reads
`/proc`, so it holds on Linux, where CI runs, and not on macOS. The
CommunityModules and TLAPS modules are placed beside the spec, unless the spec has a module of that name. TLC also
gets the CommunityModules jar on its class path, as Examples' CI gives it.
Each checker's command enables what TLC allows by default, such as Manyan's
`-allow-io` for `IOUtils`. Of a run that does not reach the recorded result,
the last 40 lines of output are kept, and the checker's page shows them, so
that anyone can judge it.

Each checker whose command supports multiple workers (`{workers}`) also runs
the same suite with 4 workers (`make multiworker`), and the real-specs page
checks verdict and distinct-state parity against its single-worker run to catch
concurrency defects.

## Corpus tiers

Public specs beyond tlaplus/Examples are listed in tiers, one manifest each in
`corpora/`: every source with its commit and license, and the models to check.
The runner fetches each source at that commit when it runs (`make corpus
CHECKER=manyan TIERS=replication`); the arena keeps no spec text, and a
repository with no license is left out. The Corpus page shows, per model, each
checker's verdict and states. Its times come from one job on one runner, where
the checkers take turns on each model, as the timing track does, for the models
every timed checker gets right.

- `replication`: Jack Vanlightly's Raft variants and BookKeeper protocol.
- `transactions`: PingCAP's specs for TiDB, and Lorin Hochstein's snapshot
  isolation.
- `consensus`: Ceph's Paxos, and PaxosStore.
- `cloud`: logs on object storage, lakehouse table formats, and MongoDB's
  transactions.

A model's expected result is one TLC run of it as published, with one worker,
made when it joined: the verdict and, for a pass, the distinct states. Where a
spec leaves deadlock checking on and TLC reports a deadlock, that is its
result, marked "deadlock (as configured)". TLC is the reference here, not an
oracle: a difference is a dispute until a finding settles it. A model TLC did
not finish within 120 s, or could not check, is excluded, and the manifest
says why. Every checker has the same time limit on a model: 300 s, or ten times
what TLC took on a hosted runner
([run 52068260140](https://github.com/soasme/tlaplus-arena/actions/runs/52068260140))
where that is longer.

`python -m arena.discover` lists public repositories that may join: the most
starred of the TLA language on GitHub that have a license file, a `.cfg`
beside its module, and no manifest yet. It only proposes. A license GitHub
cannot name (`NOASSERTION`) has to be read, and a model joins only with its TLC
run.

## Repeatability

A search with several workers can lose states, or a violation, in one run and
not in the next, so a single run can hide the bug. The repeatability track runs
every model of the real-specs track, and the two specs of
[tlaplus/tlaplus#1569](https://github.com/tlaplus/tlaplus/issues/1569), 20 times
each with 1, 4 and 8 workers (`make repeatability`), for every checker whose
command supports workers, with the same rules for each.

A run gives a verdict with its exit status (75 and 255 as one) and, for a pass,
the distinct states where the checker prints them. A search that stops at a
violation or an error has seen as many states as its schedule let it, so their
number is not compared. A checker's usual 1-worker result of a model is the
reference. The page shows, per worker count, the share of runs that give it, and
lists every model where any run did not, with 1 worker too. It is not compared
with another checker's result, so a checker that is wrong in every run has a
full share.

A model is not repeated where the first 1-worker run times out or runs out of
memory. A model
whose spec, or a module beside it that it extends or instantiates, `ASSUME`s
something of `TLCGet("config").worker` counts with 1 worker only, for every
checker, here and in the multi-worker comparison of the real-specs track: with
more, TLC too gives another result. The page names each with why. The specs are
read when the site is built (`examples.one_worker`). `DieHard/MCDieHardest` is
one: TLC exits 10 on it with more workers. The runs are split into ten shards per checker, and a shard starts no
run after five hours; the page counts the models a checker was repeated on.

Two specs come from #1569. Both bound the search with a `CONSTRAINT` on
`TLCGet("level")`, the length of the path by which a state was first reached,
which can depend on the order of the search. TLC's maintainer answers there that
a constraint on it may miss violations with several workers, so read a
difference on these two with that in mind. They are feature tests too.

The share is measured on a hosted runner with four CPUs, so 8 workers are more
threads than CPUs. It says nothing about another machine or more workers, and 20
runs can miss a result that comes up rarely.

## Performance

No number is a ratio to another checker.

A real-specs run starts no model that could end past five and a half hours, so
that a slow checker's job still ends in time to publish. Its pages say it timed
out at N of M models, the rest are not counted, and it is not timed.

A checker is timed when it solves at least 90% of the models of the real-specs
track, that is, reaches the recorded result on them within the timeout. Every
number is taken over the same models for every timed checker: those every timed
checker solves. A model one timed checker fails is left out for all, so a
failure neither adds time nor saves it. A checker that solves models the others
do not gets no credit for them here; the real-specs track counts them. A checker
that solves fewer is not timed with the others, so that one weak checker does not
narrow the models every other checker is timed on. It is timed beside TLC instead,
on the models it solves, the same number of rounds on one runner, and is not
ranked (`make timing-own`): its time compares with that TLC time and no other.

The scaling runs take every checker with a worker option, on the models of the
six that it solves, one job for each model. The Report page gives every checker's
counts and times in one table, and says why where there are none.

Three jobs on GitHub-hosted runners each time a third of the models with every
timed checker (`make timing`), with one worker, and the publish job joins them.
So the checkers of one model share a machine, and every checker's sum is taken
over the same models on the same machines. The checkers take turns on each model, so that a slow spell of
the machine falls on all of them, and each of the three rounds starts with the
next checker, so that none always runs first. No round starts that would end
past five hours, since a hosted job ends at six, and a result file says how many
rounds it has. A model counts for a checker only
if it reaches the recorded result in every round.

- *CPU time* is the user and system time of the checker's process, every
  thread included, summed over those models. It is the time the overview shows.
  TLC's includes the JVM's compiler and garbage-collector threads.
- *Wall time* is the wall-clock time of the same runs, summed.
- *Memory* is the median peak resident memory of the same runs. TLC's
  includes the JVM's.
- *Max depth*, *states generated*, *distinct states*, *generated / min*, and
  *distinct / min* come from each checker's TLC-format statistics and progress
  lines over the complete-search (passing) models among those shared models;
  rates divide the summed state counts by the summed wall-clock minutes. A
  checker whose output omits them is reported as not exposing these metrics.

CPU time, wall time and memory are taken per round, and the page shows the
median of the rounds with the least and most of them. The states per minute
derive from the median wall time and show no range. Checkers are placed by CPU
time. Checkers whose ranges overlap are tied, and so is a chain of them: a new
place starts only where a range lies wholly above every range before it. A
shared place is shown as "2=". The range covers one
set of runners on one day. It says nothing about another machine, and three rounds are
few. Small models mostly measure startup, which for TLC includes starting the
JVM.

On the performance page, summary tables separate *exhaustive verification*
(passing models that explore the complete state graph) from *counterexample
discovery* (models where a violation is expected and search stops early).
The performance page also gives every timed model's CPU time, peak memory,
depth, state counts, and states per minute for every timed checker.

### Time by worker count

Each checker whose command supports workers also runs six fixed Examples models
(`SCALING_MODELS` in `timing.py`) with 1, 2, and 4 workers (`make scaling`), one
job for each model, taking turns for three rounds in the same way. The page
shows the summed wall-clock time at each worker count with its range, over the
models the checker brings to the recorded result in every run, and marks a time
that overlaps the checker's one-worker range as a tie.

It claims no speedup. The models take seconds or less, so for the faster
checkers much of a time is startup, and a hosted runner has four CPUs. The
roadmap plans dedicated hardware and larger models.

## Comparing a Manyan build

The `compare` workflow is for work on Manyan, not for the site. It takes a
soasme/manyan commit, builds it as Manyan's release builds linux-x86_64, and
times that build with `-comp`, the same build without it, and ttla, in turns on
one runner over the models of the site's performance table, three rounds. Its
totals cover the models all three solve, so they are not those of the site's
table, and nothing of it is published: the numbers are in the run's summary and
artifact. `-comp` compiles C while it checks, in a fresh temporary directory
each time, and that CPU time counts. A check's CPU time here is its cgroup's,
which includes a compiler that Manyan stops before it ends and does not wait
for; the site's tracks read the process's resource usage, which would leave that
out.

Given a `base` commit or tag as well, the workflow builds that the same way, and
in the same rounds runs it and the commit's build with `-jit`. The summary then
sets the two side by side for every model: median wall and CPU seconds, distinct
states, and a tie, `=`, where the two builds' rounds overlap. Three rounds make
a narrow spread, so one model marked faster or slower can be noise.

## When it runs

A manual run measures every checker it is given. The weekly run measures what
has changed since the published results (`src/arena/plan.py`), and the rest
keep their published numbers, with their date and run:

- a checker's conformance, feature coverage, real specs and worker counts when
  its revision, TLC or that track's specs changed, or it has no result yet;
  conformance also when FuzzTLA's generator or the checker's preset did;
- the timed tracks, which are one run over every checker, when any checker or
  the specs did; timing beside TLC only for the checkers that changed;
- repeatability only when a checker's revision changed, and only for it; the
  corpus when its revision or a tier changed.

Repeatability and the corpus compare with `weekly-baseline.toml` until a checker
has a published result of them, so a new checker's first run of either is
started by hand.

## Running it yourself

You need JDK 25, Maven, Python with [uv](https://docs.astral.sh/uv/), and the
toolchain of the checker (cargo, a C compiler, Zig, or LLVM/lld).

```sh
make conformance CHECKER=manyan ENTRIES=1000   # FuzzTLA campaign, with a new seed
make examples CHECKER=manyan                   # tlaplus/Examples
make timing                                    # time the checkers results/examples lets it
make scaling CHECKERS="manyan tlc"             # fixed models at 1, 2, 4 workers
make repeatability CHECKER=manyan              # every model 20 times at 1, 4, 8 workers: hours
make findings                                  # FuzzTLA's findings
make site                                      # the site, into .obj/site
```

`FUZZTLA=DIR` uses an existing FuzzTLA checkout instead of cloning the pin.

## Joining

A checker joins the board in two steps:

1. Add a generic-checker preset and a build target for it to FuzzTLA
   ([guide](https://github.com/tlaplus/fuzztla/blob/main/docs/manual/generic-checker.md)).
2. Add a table for it to `checkers.toml` here, with the `preset`, the `build`
   target, and the command line that checks a spec (`run`).

The next weekly run measures it. A checker should exit with TLC's
statuses and print TLC's statistics line. Without them, it can only agree on
pass or fail. [CONTRIBUTING.md](https://github.com/soasme/tlaplus-arena/blob/main/CONTRIBUTING.md)
gives the fields and the steps.

## Appeals

Every result links to the module, output, and CI run that produced it. To
contest a result:

- For a semantic dispute or finding (such as a disagreement attributed to the
  wrong tool, or a fixed finding still marked open), open an issue or pull
  request in [FuzzTLA](https://github.com/tlaplus/fuzztla)
  naming the finding or module.
- For a checker's command line, build flags, or output parsing here, open an
  issue or pull request in
  [tlaplus-arena](https://github.com/soasme/tlaplus-arena).

## Charts

Every chart sits beside a table with the same numbers, and draws one number
per checker, on a scale that starts at zero. Checkers are drawn best first:
the fewest defects, disputes, findings, seconds or megabytes, and the most
agreement or recorded results. Checkers with the same number are drawn by name.

## Order of rows

A table lists checkers by rank, with TLC first and checkers without a place
last, and then by name. A table that shows a score sorts by it, and a tie goes
by name: the Conformance tables by agreement, the Performance table by CPU place,
and the Findings table by the fewest findings. Models, corpora and findings run
by name, and a checker's measured versions run newest first. The rules are in
`src/arena/order.py`.

## Limits

- A conformance campaign tests what FuzzTLA generates: small modules that
  combine many operators, not large state spaces. The real-specs track covers
  the specs people write.
- Generated modules extend no Apalache module, so the Apalache-specific
  operators are not tested.
- The real-specs track covers only the models Examples can check within a minute.
  Larger models need more time than a hosted runner has.
- Apalache is not measured yet. It is a symbolic checker, so it needs a track of
  its own.

## Roadmap

- A dedicated bare-metal machine as the CI runner, so that every checker runs
  on unshared hardware. Until then, every number comes from GitHub's hosted
  runners, which are shared virtual machines.
