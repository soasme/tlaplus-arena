# Contributing

You can add a model checker, add specs to a corpus, or report a problem. This guide covers each.

Every number on the site comes from the `arena` workflow in CI. A local run checks your change. It is never published, and nothing under `results/` goes into a commit.

You need JDK 25, Maven, [uv](https://docs.astral.sh/uv/) and the toolchain of your checker to run anything below. `make check` needs only uv.

The arena's author also writes Manyan, one of the checkers. If you wrote the checker you propose, say so in the pull request.

## Add a model checker

### Choose how the arena gets the checker

The default is FuzzTLA. It pins each checker's revision and builds it, and this repository pins FuzzTLA.

1. Add a generic-checker preset and a build target for the checker to [FuzzTLA](https://github.com/tlaplus/fuzztla). Its [guide](https://github.com/tlaplus/fuzztla/blob/main/docs/manual/generic-checker.md) says how.
2. Open a pull request here that adds a table to `checkers.toml` and moves the `fuzztla` submodule to the FuzzTLA commit that has your preset.

The exception is a release archive. A table with a `url` is fetched from a release, not built. The checkers FuzzTLA does not pin come this way from [tlaplus-mc-standalone](https://github.com/soasme/tlaplus-mc-standalone), and Manyan and sTLA+ come from their own releases. A release is built by its publisher, so part of a difference in speed can be the build. Open an issue before you send a pull request that uses `url`.

A checker with a `preset` also runs the FuzzTLA campaigns (PBT, GBT and MT). A checker with only a `url` has none, and its page says "No FuzzTLA preset".

### The fields of a table

The table's name is the checker's id, such as `[manyan]`. Results and pages use it. A table with no `run` is a known checker the arena does not measure yet.

| Field | Meaning |
| --- | --- |
| `name` | The name the site shows. |
| `repo` | The checker's repository URL. Its page links the commits there. |
| `language` | The language it is written in. |
| `preset` | Its generic-checker preset in FuzzTLA, such as `generic/manyan.toml`. The FuzzTLA campaigns run the checker by it. With a `url`, `make checker` copies the archive's executable to where the preset expects it. |
| `build` | The `make` target in FuzzTLA that builds the preset's executable. TLC's is `package`. |
| `url` | A release archive, `tar.gz`, for a checker that is not built by FuzzTLA. |
| `sha256` | The archive's SHA-256. `make checker` stops when the download has another digest. |
| `commit` | The full commit the archive is built from. The site names it as the measured revision. |
| `exe` | The executable's path below the archive's one top directory. |
| `run` | The command line that checks one spec, as a list of arguments. The placeholders are below. |
| `errors` | Write `"nonzero"` if the checker exits with another status than TLC's. Then the arena does not compare which kind of failure it names. |
| `flags` | Arguments the conformance track puts before those of the preset's command, for a table that runs a preset's checker another way, such as `["-jit"]`. |
| `findings` | The labels of its findings in FuzzTLA's `findings/`. |
| `unstable` | The URL of the open issue that says its results vary between runs of the same input. |
| `unsolved` | Why it solves none of the real specs. The Report page shows it. |
| `note` | What its page says about it first, such as how its release is built. |

Every table needs `name`, `repo` and `language`. To be measured, it also needs a `run`, and either a `preset` and a `build`, or a `url`, `sha256`, `commit` and `exe`.

The placeholders in `run` are these:

| Placeholder | Value |
| --- | --- |
| `{exe}` | The executable of the preset, or of the archive. |
| `{fuzztla}` | The FuzzTLA checkout. |
| `{community}` | The directory of the CommunityModules jar, so `{community}/modules.jar` is the jar. |
| `{mailapi}` | The mailapi jar. |
| `{dir}` | The directory that holds the spec. |
| `{module}` | The path of the `.tla` file. |
| `{config}` | The path of the `.cfg` file. |
| `{workers}` | The worker count. |

Use `{dir}/.states` for a checker's state directory, as the other tables do, so that a run writes nothing beside the spec.

For a release archive, name the file `<id>-<version>-linux-x86_64.tar.gz`. Then the site shows the version beside the commit. Get the digest with `curl -fsSL URL | sha256sum`.

### The rules a checker meets

- Every checker runs with the same settings on the same inputs. In the real-specs and corpus tracks each model runs with one worker and is killed after 300 s or 8 GB of memory. A checker whose `run` has `{workers}` also runs with four workers, and the arena compares that run with its single-worker one.
- `run` is one command for every spec. It holds no flag for a single model or for the specs of the arena.
- The command enables what TLC allows by default. Manyan's `-allow-io` is an example.
- TLC is the reference of agreement, not an oracle. A difference from TLC is a dispute. A FuzzTLA finding, judged against TLA⁺'s semantics, turns a dispute into a defect, and a finding that rules against TLC takes the count off the checker.
- A checker should exit with TLC's statuses and print TLC's statistics line. Without them it can only agree on pass or fail, and you set `errors = "nonzero"` if its statuses differ.
- Say in `note` what a reader needs to read its numbers, such as a release built with profile-guided optimisation.

[Methodology](docs/methodology.md) defines the outcomes and the ranking.

### Try it on one corpus

Build the checker and run it on one tier of the corpora. This example uses the `cloud` tier.

```sh
make checker CHECKER=mychecker
make corpus CHECKER=mychecker TIERS=cloud
```

`make checker` builds FuzzTLA, then builds or fetches the checker. `make corpus` fetches each source at its pinned commit and writes `results/corpus/cloud/mychecker.json`. Count the outcomes of the run with this:

```sh
python3 -c "import collections, json; print(collections.Counter(r['outcome'] for r in json.load(open('results/corpus/cloud/mychecker.json'))['runs']))"
```

`make examples CHECKER=mychecker MAX_RUNTIME=00:00:05` does the same for the models of tlaplus/Examples. `results/` is ignored by git. Do not commit it, and do not publish a local run.

To unpack a release archive on its own, run `uv run arena fetch mychecker`. It checks the digest.

### What the pull request holds

- The table in `checkers.toml`.
- For a checker with a preset, the `fuzztla` submodule moved to the FuzzTLA commit that has it, and a link to that FuzzTLA pull request.
- For a release archive, the release's URL and the issue where the maintainer agreed to it.
- The outcome counts of your local run on one corpus, pasted in the description.
- `make check` passing. It runs pytest, ruff and pyright.
- A line in `CHANGELOG.md`.

After the merge, the next weekly run measures the checker. The first repeatability and corpus runs of a new checker start by hand, so ask the maintainer.

## Add a corpus or models

A corpus tier is one file, `corpora/<tier>.toml`. `make corpus` runs every tier except `examples`, which is generated from tlaplus/Examples (`uv run python -m arena.corpus CHECKOUT`). To add models, add them to a source of an existing tier, or add a `[[source]]` there. For a set of specs of another kind, add a new file and describe it in the tier list of [Methodology](docs/methodology.md#corpus-tiers).

The arena keeps no spec text. It fetches each source at its pinned commit.

### A source

```toml
[[source]]
repo = "https://github.com/Vanlightly/s3-wal-collection"
commit = "d7a27fd742550cb3164fb844b3a561bdde8c7441"
license = "MIT"
excluded = [
  { config = "oswald/Oswald.cfg", reason = "TLC does not finish it within 120 s." },
]
models = [
  { config = "s2c/S2C.cfg", module = "s2c/S2C.tla", runtime = "00:00:55", timeout = 550, status = 0, states = 684441, depth = 82 },
  { config = "walgit/Walgit.cfg", module = "walgit/Walgit.tla", runtime = "00:00:01", status = 12, violates = ["ValidManifest"] },
]
```

| Field | Meaning |
| --- | --- |
| `repo` | The GitHub URL of the repository. |
| `commit` | The full 40-character commit. |
| `license` | The licence's SPDX id, as GitHub names it. |
| `models` | The models to check. |
| `excluded` | The models left out, each with its `config` and a `reason`. |

A model has these fields:

| Field | Meaning |
| --- | --- |
| `config` | The `.cfg` path from the repository's root. It names the model. |
| `module` | The `.tla` path from the repository's root. |
| `runtime` | TLC's run time as `hh:mm:ss`. |
| `status` | The exit status of TLC's run: 0 for a pass, 11 for a deadlock, 12 for a violated safety property, 13 for a violated liveness property. |
| `states` | The distinct states TLC found. Give it for a pass. |
| `violates` | The names TLC's violation line gives, for a status of 12 or 13. |
| `depth` | The depth of TLC's search. Readers use it. The arena does not. |
| `timeout` | The seconds each check may take. Set it to ten times `runtime` where that is more than the default 300 s. |
| `note` | What a reader should know about the result. Where the spec leaves deadlock checking on and TLC reports one, write `deadlock (as configured)`. |

### What is left out

- A repository with no licence. A licence GitHub cannot name (`NOASSERTION`) has to be read by a person before the source joins.
- A model TLC does not finish within 120 s.
- A model TLC cannot check. Two examples are a `.cfg` that assigns no value to a constant the module declares, and a spec TLC cannot parse.

List each excluded model with its reason, in the words the existing files use. Every checker has the same limit on a model: 300 s, or ten times TLC's run time where that is longer.

`uv run python -m arena.discover` lists public repositories that may join. It proposes only. It asks GitHub through the `gh` command, so `gh` must be logged in.

### Where the expected results come from

Each model's result is one TLC run of it as published, with one worker. Use the command of the `tlc` table in `checkers.toml`. Build TLC with `make fuzztla libraries` first.

```sh
TLA2TOOLS=$PWD/.obj/fuzztla/target/tla2tools.jar
COMMUNITY=$(echo $PWD/.obj/CommunityModules-*)
MAILAPI=$(echo $PWD/.obj/mailapi-*.jar)
cd SPEC_DIRECTORY
java -XX:+UseParallelGC -cp "$TLA2TOOLS:$MAILAPI:$COMMUNITY/modules.jar" tlc2.TLC \
  -fp 0 -seed 0 -workers 1 -metadir /tmp/states -config Model.cfg Model.tla
echo "exit status $?"
```

Replace `SPEC_DIRECTORY`, `Model.cfg` and `Model.tla` with your spec's directory and files. The exit status is `status`. TLC's last lines give the distinct states (`states`) and the depth (`depth`). A violation names what it broke (`violates`).

Then check the file. Run TLC through the arena on your tier, and expect every model to come back `agree`.

```sh
make corpus CHECKER=tlc TIERS=mytier
```

The pull request holds the corpus file, the TLC revision you used, and that run's outcome counts.

## Report a problem

Open an issue at <https://github.com/soasme/tlaplus-arena/issues/new/choose>. Search the [open issues](https://github.com/soasme/tlaplus-arena/issues) for a duplicate first. Name an issue for what it says, as in "IronTLA 53fe841: false violation on EWD998PCal".

### A wrong result for a checker

Use the "Wrong result" form. Give these:

- The checker and the version or commit the page shows for it.
- The model or the generated module, and the page where you saw the result.
- The expected result and the actual result. TLC's result is the expected one unless you say why not.
- The command that reproduces it. It is the checker's `run` line in `checkers.toml` with the placeholders filled in.

### A checker author disputes a result

Use the "Dispute a result" form. A dispute is not yet a defect, and every result links to the module, output and CI run that made it. Say which result you contest and why: that the module or model is not valid TLA⁺, that TLC is the one in error, or that the arena runs the checker wrongly. A claim about TLA⁺ semantics, such as a finding filed against the wrong tool or a fixed finding still marked open, goes to [FuzzTLA](https://github.com/tlaplus/fuzztla/issues). A problem with a checker's command line, build or output parsing here stays in this repository.

### A bug on the site

Use the "Site bug" form. Give the page, what you expected, what you saw, and your browser.
