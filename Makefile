# The arena's pins, and the commands CI runs. Move a pin with its date in the commit.
#
# FuzzTLA (tlaplus/fuzztla) lives as the `fuzztla` git submodule
# so Dependabot tracks it. It pins TLC and every checker's revision, and builds them.
FUZZTLA_URL = $(shell git config -f .gitmodules --get submodule.fuzztla.url)
FUZZTLA_REV = $(shell git submodule status -- fuzztla | awk '{ if (substr($$1, 1, 1) == "U") exit 1; sub(/^[-+]/, "", $$1); print $$1 }')
EXAMPLES_REV = $(shell python3 -c "import tomllib; print(tomllib.load(open('corpora/examples.toml', 'rb'))['source'][0]['commit'])")
TLAPM_REV = c8ddc44a80b621989f96a9ee2c371301c52b109f
# TLC is one tla2tools snapshot, in place of the newest one FuzzTLA's POM would
# resolve. This one is TLC cc8aa01, and Central keeps it until 2027-03-24.
# tlc-pin.yml opens an issue when there is a newer one.
TLA2TOOLS_VERSION = 1.8.0-20261224.202613-149
TLA2TOOLS_SHA256 = a98382595d9ed128e6e49e43fa9ec2165f961636409e4e0a4e242e991ab50edd
# The TLC commit that snapshot is built from, as results name it.
TLC_REV = cc8aa01
# TLC's command line also needs the one library its POM declares.
MAILAPI_URL = https://repo1.maven.org/maven2/com/sun/mail/mailapi/1.6.8/mailapi-1.6.8.jar
# The same bytes from a second host, for when Central rate-limits a runner. MAILAPI_SHA256 decides.
MAILAPI_MIRROR = https://maven-central.storage-download.googleapis.com/maven2/com/sun/mail/mailapi/1.6.8/mailapi-1.6.8.jar
MAILAPI_SHA256 = 7e48062979926440efc304514035bff83199d9fbb34470fbc6355f0827755914
COMMUNITY_REV = 202611060952
COMMUNITY_SHA256 = a3b27c40f1fb5085f30c6ead37e918457f8cfc62c1e50a1dc668ef592ad2b5fb

OBJ := .obj
FUZZTLA ?= $(OBJ)/fuzztla
EXAMPLES = $(OBJ)/Examples-$(EXAMPLES_REV)
TLAPM = $(OBJ)/tlapm-$(TLAPM_REV)
COMMUNITY = $(OBJ)/CommunityModules-$(COMMUNITY_REV)
MAILAPI = $(OBJ)/mailapi-1.6.8.jar
export FUZZTLA

ARENA := uv run --quiet arena
CHECKER ?= manyan
BUILD = $(shell python3 -c "import tomllib; print(tomllib.load(open('checkers.toml', 'rb'))['$(CHECKER)'].get('build', ''))")

# Campaign size and the models' runtime cap; CI's defaults, smaller for a quick local run.
HOW ?= pbt
ENTRIES ?= 10000
WORKERS ?= 4
MAX_RUNTIME ?= 00:01:00
TIMEOUT ?= 300
# A campaign draws a fresh seed. SEED and MAX_CPUS, from a result file and its machine, repeat one.
SEED ?=
MAX_CPUS ?=
CAMPAIGN = --corpora $(OBJ)/corpora --entries $(ENTRIES) $(if $(SEED),--seed $(SEED)) $(if $(MAX_CPUS),--max-cpus $(MAX_CPUS))

.PHONY: bump check test lint typecheck fuzztla libraries checker conformance gbt mt coverage examples multiworker timing scaling repeatability findings site corpus corpus-timing compare

check: test lint typecheck

test:
	uv run --quiet pytest -q

lint:
	uv run --quiet ruff check src tests
	uv run --quiet ruff format --check src tests

typecheck:
	uv run --quiet pyright

# FuzzTLA at its pin, packaged: TLC's jar and the fuzzer.
fuzztla: $(FUZZTLA)/target/fuzztla.jar

$(FUZZTLA)/target/fuzztla.jar: | $(FUZZTLA)
	$(MAKE) -C $(FUZZTLA) package MVN="mvn -B -DskipTests -Dtla2tools.version=$(TLA2TOOLS_VERSION)"
	echo "$(TLA2TOOLS_SHA256)  $(FUZZTLA)/target/tla2tools.jar" | shasum -a 256 -c - || { rm $@; exit 1; }
	unzip -p $(FUZZTLA)/target/tla2tools.jar META-INF/MANIFEST.MF | grep -q "^X-Git-ShortRevision: $(TLC_REV)" || { rm $@; exit 1; }

$(FUZZTLA):
	@test -n "$(FUZZTLA_URL)" && test -n "$(FUZZTLA_REV)"
	rm -rf $@.tmp && mkdir -p $(dir $@)
	git clone -q "$(FUZZTLA_URL)" $@.tmp
	git -C $@.tmp fetch -q origin "$(FUZZTLA_REV)"  # a pull request's commit is not in the clone
	git -C $@.tmp checkout -q --detach "$(FUZZTLA_REV)"
	mv $@.tmp $@

# The jars and modules the Examples commands use; CI fetches them once, with FuzzTLA.
libraries: $(MAILAPI) $(COMMUNITY)

# CHECKER built at FuzzTLA's pin.
checker: fuzztla
	$(if $(filter-out package,$(BUILD)),$(MAKE) -C $(FUZZTLA) $(BUILD))
	$(ARENA) fetch $(CHECKER)

# CHECKER, if it comes as a release of its own repository, at that repository's latest release.
bump:
	$(ARENA) bump $(CHECKER)

conformance: checker
	$(ARENA) conformance $(CHECKER) --how $(HOW) $(CAMPAIGN)

gbt: checker
	$(ARENA) conformance $(CHECKER) --how gbt $(CAMPAIGN)

mt: checker
	$(ARENA) conformance $(CHECKER) --how mt $(CAMPAIGN)

coverage: checker libraries $(TLAPM)
	$(ARENA) coverage $(CHECKER) --tool community=$(COMMUNITY) --tool mailapi=$(MAILAPI) \
		--library $(COMMUNITY) --library $(TLAPM)/library

examples: checker libraries $(EXAMPLES) $(TLAPM)
	$(ARENA) examples $(CHECKER) --examples $(EXAMPLES) --tool community=$(COMMUNITY) --tool mailapi=$(MAILAPI) \
		--library $(COMMUNITY) --library $(TLAPM)/library --max-runtime $(MAX_RUNTIME) --timeout $(TIMEOUT)

multiworker: checker libraries $(EXAMPLES) $(TLAPM)
	$(ARENA) examples $(CHECKER) --examples $(EXAMPLES) --tool community=$(COMMUNITY) --tool mailapi=$(MAILAPI) \
		--library $(COMMUNITY) --library $(TLAPM)/library --workers $(WORKERS) \
		--max-runtime $(MAX_RUNTIME) --timeout $(TIMEOUT) --out results/multiworker/$(CHECKER).json

# Each tier of corpora/ beyond the real specs, fetching its sources at their pinned commits.
TIERS ?= $(filter-out examples,$(basename $(notdir $(wildcard corpora/*.toml))))
corpus: checker libraries $(TLAPM)
	for tier in $(TIERS); do $(ARENA) corpus $(CHECKER) $$tier --sources $(OBJ)/sources --tool community=$(COMMUNITY) \
		--tool mailapi=$(MAILAPI) --library $(COMMUNITY) --library $(TLAPM)/library --timeout $(TIMEOUT) || exit; done

# Like `timing`, so build each checker first. It times what results/corpus lets it.
corpus-timing: libraries $(TLAPM)
	for tier in $(TIERS); do $(ARENA) corpus-timing $$tier --sources $(OBJ)/sources --tool community=$(COMMUNITY) \
		--tool mailapi=$(MAILAPI) --library $(COMMUNITY) --library $(TLAPM)/library --timeout $(TIMEOUT) || exit; done

# The timed runs take turns between checkers, so build each one first (make checker CHECKER=...).
# `timing` times those that results/examples lets it; `scaling` times CHECKERS.
TIMED = --examples $(EXAMPLES) --tool community=$(COMMUNITY) --tool mailapi=$(MAILAPI) \
	--library $(COMMUNITY) --library $(TLAPM)/library --timeout $(TIMEOUT)
CHECKERS ?= $(CHECKER)

timing: libraries $(EXAMPLES) $(TLAPM)
	$(ARENA) timing --shard $(SHARD) --shards $(SHARDS) $(TIMED)

scaling: libraries $(EXAMPLES) $(TLAPM)
	$(ARENA) scaling $(CHECKERS) --shard $(SHARD) --shards $(SHARDS) $(TIMED)

# A Manyan BINARY built from COMMIT, with and without -comp, beside ttla (make checker CHECKER=ttla first).
compare: libraries $(EXAMPLES) $(TLAPM)
	$(ARENA) compare $(BINARY) --commit $(COMMIT) --out $(OBJ)/compare $(TIMED) \
		$(if $(BASE),--base $(BASE) --base-commit $(BASE_COMMIT))

# CHECKER beside TLC on the models it solves, for one too few to be timed with the others.
timing-own: checker libraries $(EXAMPLES) $(TLAPM)
	$(ARENA) timing-own $(CHECKER) $(TIMED)

# Every model REPEATS times at 1, 4 and 8 workers: hours of runs, for CI only. SHARD of SHARDS splits them.
REPEATS ?= 20
SHARD ?= 0
SHARDS ?= 1

repeatability: checker libraries $(EXAMPLES) $(TLAPM)
	$(ARENA) repeatability $(CHECKER) $(TIMED) --max-runtime $(MAX_RUNTIME) \
		--runs $(REPEATS) --shard $(SHARD) --shards $(SHARDS)

findings: | $(FUZZTLA)
	$(ARENA) findings

site: $(EXAMPLES)
	$(ARENA) site $(OBJ)/site --examples $(EXAMPLES)

$(OBJ)/Examples-% $(OBJ)/tlapm-%:
	rm -rf $@.tmp && git init -q $@.tmp
	git -C $@.tmp fetch -q --depth 1 https://github.com/tlaplus/$(if $(findstring Examples,$@),Examples,tlapm) $*
	git -C $@.tmp checkout -q FETCH_HEAD && mv $@.tmp $@

$(MAILAPI):
	mkdir -p $(OBJ) && { curl -fsSL --retry 3 -o $@.tmp $(MAILAPI_URL) || \
		curl -fsSL --retry 3 -o $@.tmp $(MAILAPI_MIRROR); }
	echo "$(MAILAPI_SHA256)  $@.tmp" | shasum -a 256 -c -
	mv $@.tmp $@

$(COMMUNITY):
	rm -rf $@.tmp && mkdir -p $@.tmp
	curl -fsSL --retry 3 -o $@.tmp/modules.jar https://github.com/tlaplus/CommunityModules/releases/download/$(COMMUNITY_REV)/CommunityModules-deps.jar
	echo "$(COMMUNITY_SHA256)  $@.tmp/modules.jar" | shasum -a 256 -c -
	cd $@.tmp && unzip -q modules.jar '*.tla'
	mv $@.tmp $@
