.DEFAULT_GOAL := help
WASM := $(or $(CARGO_TARGET_DIR),target)/wasm32-unknown-unknown/small
# Compile fixtures with the same command that builds a user's rule.
module = uv run -q --locked lox compile --text $(1) --out $(2)
# How many times the usual budget a rule may take: `budgets.toml` beside its schema. The folder, and what the rule says.
times = $(schema) times $(1)/schema.toml $(2)
rule_settings = $(1)/rules/$(2).toml
# The same from a rule in Rust. Cargo builds all rules of a folder at once, since only it knows what changed. Its linker
# then takes out one rule with all that this needs. It gets the options that rustc gives for a module.
# First the folder, and a target folder that keeps concurrent builds apart.
# Trim the absolute OUT_DIR of generated kinds from panic locations in the ordinary module.
crate = $(crate_env) cargo rustc -q --locked --lib --crate-type staticlib --profile rule --target wasm32-unknown-unknown $(if $(2),--target-dir $(2)) $(3) -p $(notdir $(1))
crate_env = CARGO_PROFILE_RULE_TRIM_PATHS=all
lld = $(eval lld := $$(shell rustc --print target-libdir)/../bin/rust-lld)$(lld)
says = cargo run -q --locked --bin $(1)-says --
# The folder, the name of the file, what to write, what the files between are called, and that target folder.
linked = $(call says,$(notdir $(1))) $(2) > $(4).rs.json \
	&& $(lld) -flavor wasm --no-entry --gc-sections -z stack-size=1048576 --stack-first --no-demangle --export=judge.$(2) \
	  $(if $(5),$(5)/wasm32-unknown-unknown/,$(dir $(WASM)))rule/lib$(subst -,_,$(notdir $(1))).a -o $(4).raw.wasm \
	&& $(schema) finish$(lines) $(1)/schema.toml $(4).rs.json $(call rule_settings,$(1),$(2)) $(4).raw.wasm $(3)
# The folder, the name of the file, what to write, a folder for the files between, and that target folder.
rust = $(call crate,$(1),$(5)) && $(call linked,$(1),$(2),$(3),$(or $(4),target)/$(2),$(5))
# A module of measurements in Rust, for rules in every language: the folder with the schema, and the name of its crate. It
# goes where rules, hosts and `lox-schema` look for it.
measures = cargo build -q --locked --lib --profile rule --target wasm32-unknown-unknown -p $(2) \
	&& cargo run -q --locked -p loxodrome-schema -- measures $(1)/schema.toml measures/lib.rs \
	  $(dir $(WASM))rule/$(subst -,_,$(2)).wasm $(or $(measures_out),$(1)/measures/$(2).wasm)

# The same from a rule in TypeScript: `build.mjs` checks it and reads it, and the compiler of rules in Python does the
# rest. The folder, the name of the file, what to write, and what the files between are called.
schema = cargo run -q --locked -p loxodrome-schema --
ts_compiler = cargo run -q --locked -p loxodrome-compiler --
typescript = $(call trees,$(1),$(4),$(1)/rules/$(2).ts $(4)) && $(call compiled,$(1),$(2),$(3),$(4),$(4))
# The folder, what the files from its schema are called, and each rule with what its files are called.
trees = $(schema) layout $(1)/schema.toml > $(2).schema.json && $(schema) python $(1)/schema.toml > $(2).kinds.py \
	&& node typescript/build.mjs $(2).schema.json $(1) $(3)
compiled = $(schema) fill $(1)/schema.toml $(4).said.json $(call rule_settings,$(1),$(2)) > $(4).ts.json \
	&& times=$$($(call times,$(1),$(4).ts.json)) \
	&& $(ts_compiler) $(if $(lines),--lines) $(4).tree.json $(5).kinds.py $(4).ts.json $(3) $$times
script = $(call typescript,$(1),$(2),$(3),target/$(2))

# One rule: its folder, the name of its file, a map for that folder, and the crate with the measurements of its schema.
use = $(patsubst %/rules/,%,$(dir $(rule)))
ifeq ($(origin use),command line)
override use := $(patsubst %/,%,$(use))
endif
map ?= $(firstword $(wildcard $(use)/data/*.json $(dir $(use))data/$(notdir $(use)).json))
trying = target/try/$(use)
# What a recipe says would stand in the JSON.
$(if $(json),.SILENT:)
own = $(shell sed -n 's/^name = "\(.*\)"/\1/p;/^\[lib/q' $(wildcard $(use)/measures/Cargo.toml) < /dev/null)

.PHONY: help
help: ## Display this help
	@awk '/^[a-zA-Z_-]+:.*## / {split($$0, a, ":.*## "); printf "  %-10s %s\n", a[1], a[2]}' $(MAKEFILE_LIST)

.PHONY: check
check: ## Check a rule with its examples, and judge the small map
	uv sync -q --locked
	uv run lox check --text example/playground
	uv run python -m example.judge example/data/playground.json || test "$$?" = 4

# The installed CLI owns discovery, checks, reports, output paths and comparisons.
# Only a checkout can build Rust, TypeScript and custom measurements.
lox = uv run -q --locked lox $(1) --make
on_map = $(if $(filter command line environment,$(origin map)),--map "$(map)") $(if $(json),--json,--text)

.PHONY: try
try: ## Everything a machine can say about one rule: make try rule=FILE [map=FILE] [json=1]
	@$(call lox,try) "$(rule)" $(on_map)

.PHONY: module
module:
	@$(call lox,compile) --text "$(rule)"

.PHONY: own-measures
own-measures: $(use)/schema.toml $(use)/measures/Cargo.toml
	@$(call measures,$(use),$(own))

# All rules of a folder. One that stands there in several languages is one rule, and the first of them is taken.
all_files = $(filter-out %/__init__.py,$(wildcard $(addprefix $(use)/rules/*,.py .rs .ts)))
all_names = $(sort $(basename $(notdir $(all_files))))
all_rules = $(foreach name,$(all_names),$(firstword $(filter $(use)/rules/$(name).%,$(all_files))))
all_modules = $(patsubst %,$(trying)/%.wasm,$(all_names)) $(if $(own),$(use)/measures/$(own).wasm)

.PHONY: modules
modules:
	@test -f "$(use)/schema.toml" || { echo "make judge use=FOLDER [map=FILE], or make show: a folder with schema.toml and rules/, such as example/playground"; exit 2; }
	@test -n "$(all_rules)" || { echo "$(use)/rules has no rule: .py, .rs or .ts"; exit 2; }
	@test -f "$(map)" || { echo "there is no map$(if $(map), $(map)). Add map=FILE, or put one into $(use)/data"; exit 2; }
	@test -z "$(profile)" || test -f "$(profile)" || { echo "there is no profile $(profile)"; exit 2; }
	@$(call lox,compile) --text "$(use)" > /dev/null

.PHONY: judge
judge: ## Judge a map with all rules of a folder: make judge use=FOLDER [map=FILE] [profile=FILE] [json=1]
	@$(call lox,judge) "$(use)" $(on_map) $(if $(profile),--profile "$(profile)") || test "$$?" = 4

# An installed CLI can read a checkout without syncing or writing bytecode there.
explain_cli = $(if $(wildcard .venv/bin/lox),.venv/bin/lox,uv run -q --locked lox)
.PHONY: explain
explain: ## Explain one key: make explain key=KEY use=FOLDER [rule=FILE] [map=FILE] [profile=FILE] [html=FILE] [report=FILE] [json=1]
	@PYTHONDONTWRITEBYTECODE=1 $(explain_cli) explain --make "$(key)" "$(use)" $(on_map) $(if $(profile),--profile "$(profile)") $(if $(rule),--rule "$(rule)") $(if $(html),--html "$(html)") $(if $(report),--report "$(report)")

showing = target/show/$(use)
.PHONY: show
show: modules ## The same in a page, with the map drawn: make show use=FOLDER [map=FILE] [profile=FILE]
	@mkdir -p $(showing)/rules
	@cargo build -q --locked --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine
	@cp $(WASM)/loxodrome_engine.wasm $(showing)/engine.wasm
	@cp page/core.mjs page/rules.mjs page/index.mjs page/show.mjs $(trying)/schema.json $(showing) && cp $(all_modules) $(showing)/rules
	@cp page/show.html $(showing)/index.html && cp $(map) $(showing)/map.json && cat $(or $(profile),/dev/null) > $(showing)/profile.toml
	@printf '%s\n' $(notdir $(all_modules)) > $(showing)/modules.txt
	@echo "python3 -m http.server --bind 127.0.0.1 --directory $(showing) 8000   # then open http://127.0.0.1:8000"

.PHONY: profile
profile: ## Where a rule spends its time: make profile rule=FILE [map=FILE] [against=FILE] [json=1]
	@$(call lox,profile) "$(rule)" $(on_map) $(if $(against),--against "$(against)")

# What `lox … --make` and `lox fuzz` ask for: rules="FILE …" of the folder `use`, each built to $(profiling)/FILE.wasm.
# Cargo and Node look at everything in each run, because only they know what they read. What follows them takes no time.
# A rule that fails leaves no module, and `make -k` goes on with the others.
rules = $(rule)
# Only who asks for them in the command gets them, and no variable of the shell does.
explain =
lines =
making = $(patsubst %,$(profiling)/%.wasm,$(notdir $(rules)))
tools = $(or $(CARGO_TARGET_DIR),target)/tools
.PHONY: foreign foreign-lines foreign-plain foreign-try foreign-tools foreign-crate foreign-trees $(making)
foreign foreign-lines foreign-plain foreign-try: $(making)
foreign-trees $(making): schema = $(tools)/lox-schema
$(making): ts_compiler = $(tools)/lox-compile
foreign-tools foreign-crate $(making): says = $(tools)/$(1)-says
# The plus lets Cargo share the jobs of this make. If the crate of the rules does not compile, TypeScript still gets the
# tools, and no older program may speak for the crate.
build_tools = cargo build -q --locked -Zunstable-options --artifact-dir $(tools) -p loxodrome-schema -p loxodrome-compiler \
	--bin lox-schema --bin lox-compile
foreign-tools:
	+@$(build_tools) $(if $(filter %.rs,$(rules)),-p $(notdir $(use)) --bin $(notdir $(use))-says \
	  || { rm -f $(call says,$(notdir $(use))); $(build_tools); })
foreign-crate: foreign-tools
	@test -f $(call says,$(notdir $(use)))
	$(if $(filter foreign foreign-try,$(MAKECMDGOALS)),+@cargo clippy -q --locked -p $(notdir $(use)) --lib -- -D warnings)
	+@$(call crate,$(use),$(crate_target),$(if $(lines),$(if $(explain),--features loxodrome-rules/explain)))
$(filter %.rs.wasm,$(making)): $(profiling)/%.rs.wasm: foreign-crate
	@$(call linked,$(use),$*,$@,$(basename $@),$(crate_target))
foreign-trees: foreign-tools node_modules/.modules.yaml
	@$(schema) typescript $(use)/schema.toml > $(use)/kinds.ts
	@$(call trees,$(use),$(profiling)/all,$(foreach file,$(filter %.ts,$(rules)),$(file) $(profiling)/$(notdir $(file)))) || true
$(filter %.ts.wasm,$(making)): $(profiling)/%.ts.wasm: foreign-trees
	@test -f $(basename $@).tree.json && $(call compiled,$(use),$*,$@,$(basename $@),$(profiling)/all)

# The same modules with names and lines in them: only to measure a rule, never for a host.
# In a folder of its own, because other flags mean that everything is built anew. The folders of this computer stay out.
cargo_home = $(abspath $(or $(CARGO_HOME),$(HOME)/.cargo))
lines_target = target/lines
foreign-lines foreign-try: lines = -lines
foreign-lines foreign-try: crate_target = $(lines_target)
foreign-lines foreign-try: crate_env = CARGO_PROFILE_RULE_DEBUG=line-tables-only RUSTFLAGS="--remap-path-prefix=$(CURDIR)=. --remap-path-prefix=$(HOME)=~ --remap-path-prefix=$(cargo_home)=.cargo"

.PHONY: test-profile
test-profile: types measures ## Profile one rule in each language, and look for the names of its author
	fast=1 node tests/profile.mjs

# pnpm writes this file in each install. package.json pins the version of pnpm.
node_modules/.modules.yaml: pnpm-lock.yaml
	pnpm install --frozen-lockfile --silent
	touch $@

.PHONY: types
types: node_modules/.modules.yaml ## Print the kinds for TypeScript, and check the types of its rules
	for folder in $(patsubst %/schema.toml,%,$(wildcard */*/schema.toml)); do \
	  cargo run -q --locked -p loxodrome-schema -- typescript $$folder/schema.toml > $$folder/kinds.ts || exit 1; done
	node typescript/check.mjs tsconfig.json

.PHONY: measures
measures: ## Build the measurements that rules of the park call
	$(call measures,tests/park,park-measures)

# Both CI checks use the same prerequisite. In "make lint test" it runs once.
.PHONY: docs check-docs
# Rustdoc copies trait comments into the generated kinds. Their links need
# the rule pages on disk first. Cargo reuses all ten libraries in the second pass.
rustdoc = RUSTDOCFLAGS="$(RUSTDOCFLAGS) -D warnings" cargo doc --locked --lib --all-features --no-deps
docs: ## Build Rust reference pages in target/doc, including optional APIs
	$(rustdoc) -p 'loxodrome-*'
	$(rustdoc) --workspace
	@echo "Open target/doc/loxodrome_rules/index.html or target/doc/loxodrome_rs/index.html"

check-docs: docs
	uv run --no-project python .github/scripts/rustdoc.py
	RUSTDOCFLAGS="$(RUSTDOCFLAGS) -D warnings" cargo test --locked --workspace --features loxodrome-host/replay --doc -q

# Check the submitted files before "lox check" can format them. Keep the
# working environment intact and avoid building the Python extension.
.PHONY: quick
quick: ## Check Rust and Python formatting and Ruff in a fresh checkout
	cargo fmt --check
	UV_PROJECT_ENVIRONMENT=target/quick uv sync -q --locked --no-install-workspace
	target/quick/bin/ruff check
	target/quick/bin/ruff format --check
	UV_PROJECT_ENVIRONMENT=target/quick uv run --no-sync rumdl check .

.PHONY: docs-imports
docs-imports: ## Sort the imports of the Python in Markdown
	UV_PROJECT_ENVIRONMENT=target/quick uv sync -q --locked --no-install-workspace
	UV_PROJECT_ENVIRONMENT=target/quick uv run --no-sync rumdl check --fix .

.PHONY: lint lint-rust lint-python
lint: types measures check-docs lint-rust lint-python ## Check format, lints and types
lint-rust:
	cargo fmt --check
	cargo clippy -q --locked --all-targets -- -D warnings

lint-python: types measures
	uv sync -q --locked
	uv run lox check --text example/playground
	uv run lox check --text tests/park
	uv run lox check --text tests/frozen
	uv run lox check --text tests/survey
	uv run lox check --text tests/notices
	uv run lox check --text example/nightly
	uv run ruff check
	uv run ruff format --check
	uv run rumdl check .
	uv run pyrefly check

.PHONY: test test-fast test-rust test-python
test: check measures check-docs test-rust test-python test-command ## Test distances, the engine, the compiler, and the example in Python
test-fast: ## Only the unit tests in Rust and the contract of lox-rs, to run on each save
	cargo test -q --locked --features loxodrome-host/replay --lib --test contract

test-rust:
	cargo test -q --locked --features loxodrome-host/replay --tests

# Finish lint-python, including generation of tests/survey/kinds.py,
# before any of the three pytest workers starts collecting tests.
ci-python: workers = 3
ci-python: lint-python
test-python ci-python: check measures node_modules/.modules.yaml
	uv run lox check --text tests/park
	uv run pytest -q --ignore-glob 'tests/test_rust_*.py' $(if $(workers),-n $(workers) --dist loadfile)

.PHONY: cli-bin test-command
cli-bin: ## Build lox-rs, the command for compiled rules without Python
	cargo build -q --locked -p loxodrome-cli
test-command: cli-bin ## Compare lox-rs with the Python command, byte for byte
	uv sync -q --locked
	.venv/bin/pytest -q -n 4 --dist loadgroup tests/test_rust_*.py

.PHONY: library
library: measures ## Check and test the Python package and loxodrome-rs: distances, and the types of loxodrome.rules
	cargo fmt --check --manifest-path loxodrome-rs/Cargo.toml
	cargo clippy -q --locked --all-targets --all-features --manifest-path loxodrome-rs/Cargo.toml -- -D warnings
	cargo test -q --locked --manifest-path loxodrome-rs/Cargo.toml
	cd loxodrome && uv sync -q --locked --all-extras --reinstall-package loxodrome && uv run codespell src tests README.md && uv run ruff check src tests \
	  && uv run ruff format --check src tests && uv run pyrefly check && uv run --all-extras pytest -q
	uv run --locked --package loxodrome --all-extras pytest -q tests/test_table*.py tests/test_keep.py

.PHONY: test-try
test-try: types ## Try one rule in each language, also where nobody built the measurements before
	@set -e; park=target/unbuilt/park; \
	  mkdir -p $$park/rules $$park/measures; \
	  cp tests/park/schema.toml tests/park/budgets.toml $$park; \
	  cp tests/park/rules/chute_drops.rs tests/park/rules/chute_drops.toml $$park/rules; \
	  cp tests/park/measures/Cargo.toml tests/park/measures/lib.rs $$park/measures; \
	  rm -f $$park/measures/park-measures.wasm; \
	  $(MAKE) -s try rule=$$park/rules/chute_drops.rs; \
	  test -s $$park/measures/park-measures.wasm
	$(MAKE) -s try rule=tests/park/rules/chute_drops.ts
	$(MAKE) -s try rule=tests/park/rules/chute_drops.py
	$(MAKE) -s try rule=example/playground/rules/swing_room.py
	$(MAKE) -s judge use=example/playground/ | grep -x "findings: 1, without a verdict: 1, rules that stopped: 0"

.PHONY: test-typescript
test-typescript: types measures page/engine.wasm ## Hold compiled lines in TypeScript against what Node says of them: seconds
	cargo build -q --locked -p loxodrome-compiler -p loxodrome-schema
	node tests/typescript.mjs

# Let Cargo check all inputs, including local dependencies. The two feature
# sets otherwise write the same output between cargo build and the copy.
.PHONY: page/engine.wasm page/pieces.wasm
page/pieces.wasm: engine_options = --features pieces --target-dir target/pieces
page/pieces.wasm: WASM := target/pieces/wasm32-unknown-unknown/small
page/engine.wasm page/pieces.wasm:
	cargo build -q --locked --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine $(engine_options)
	@cp $(WASM)/loxodrome_engine.wasm $@.$$$$ && mv $@.$$$$ $@

.PHONY: page page-rules
page: types page/engine.wasm ## Build what the page needs, then open page/index.html from a server in this folder
	$(MAKE) page-rules
page-rules:
	cargo run -q --locked -p loxodrome-schema -- layout example/playground/schema.toml > page/schema.json
	uv sync -q --locked $(if $(LOX_WHEEL),--no-install-workspace)
	$(if $(LOX_WHEEL),uv pip install --python .venv/bin/python --no-deps --no-index "$(LOX_WHEEL)")
	$(call rust,example/playground,swing_room,page/swing_room.rs.wasm)
	$(call script,example/playground,swing_room,page/swing_room.ts.wasm)
	$(if $(LOX_WHEEL),.venv/bin/lox,uv run -q --locked lox) compile --text example/playground/rules/swing_room.py --out page/swing_room.py.wasm

# Fixtures in all three languages and the cases specific to one or two.
say_more = permit_signed walk_first walk_sideways walk_pace walk_middle walk_outline post_entries post_tether slide_offset chute_crossings chute_surveys post_depth frame_posts frame_sheet post_pair post_apron chute_bare
park_all = $(say_more) net_tested post_near post_passage post_strip post_load chute_ends chute_steep chute_over chute_spike chute_rises chute_band chute_run \
           pit_size pit_sides chute_drops post_rope slide_total chute_bend chute_shade post_clear chute_enters chute_turns post_room chute_grade
park_rs = $(park_all) post_doubles post_stops post_keeps
park_ts = $(park_all) post_doubles post_stops post_fills post_counts
park_py = $(park_all) slide_late

park_modules = $(foreach name,$(1),$(call module,tests/park/rules/$(name).py,target/$(name).py.wasm) && ) true
park_rust = $(foreach name,$(1),$(call rust,tests/park,$(name),target/$(name).rs.wasm,,$(2)) && ) true
park_scripts = $(foreach name,$(1),$(call script,tests/park,$(name),target/$(name).ts.wasm) && ) true

.PHONY: test-say-more
test-say-more: types measures
	$(call park_modules,$(say_more))
	$(call park_rust,$(say_more))
	$(call park_scripts,$(say_more))

.PHONY: park-sources park-rust park-one park-two park-three park-layout
park-layout:
	$(schema) layout tests/park/schema.toml > target/park.json
park-sources: park-layout
	$(call park_modules,$(park_py))
	$(call park_scripts,$(park_ts))
park-rust:
	$(call park_rust,$(park_rs))
park-one:
	$(call park_rust,$(wordlist 1,11,$(park_rs)))
park-two:
	$(call park_rust,$(wordlist 12,22,$(park_rs)),target/park-two)
park-three:
	$(call park_rust,$(wordlist 23,$(words $(park_rs)),$(park_rs)),target/park-three)

.PHONY: test-wasm wasm-checks
test-wasm: test-try test-typescript ## Judge the small map with what a page loads, in Node, and compare with Python
	$(MAKE) park-sources park-rust
	$(MAKE) wasm-checks
wasm-checks: page-rules
	node tests/wasm.mjs
	node tests/addresses.mjs
	node tests/along.mjs
	node tests/when.mjs
	node tests/page-profile.mjs
	node tests/mistakes.mjs

.PHONY: test-random-rules
test-random-rules: node_modules/.modules.yaml page/engine.wasm page/pieces.wasm ## Compare generated rules in three languages [seed=0 count=48]
	uv sync -q --locked
	cargo build -q --locked -p loxodrome-schema -p loxodrome-compiler
	$(if $(CI),timeout 120s) node tests/random_rules/run.mjs $(if $(count),$(or $(seed),0) $(count),$(seed))

.PHONY: test-native host-checks piece-checks explain-checks replay-checks combinations host-bin
test-native: test-wasm test-text test-geometry test-profile page/pieces.wasm test-random-rules ## Judge with the same modules outside of a browser, and compare with Python
	$(MAKE) explain-checks host-checks piece-checks replay-checks
explain-checks:
	.venv/bin/python -m tests.test_explain
host-bin:
	cargo build -q --locked -p loxodrome-host
combinations:
	.venv/bin/python -m tests.test_combinations > target/combinations.json
host-checks: host-bin combinations
	node tests/closed.mjs
	node tests/native.mjs
	node --experimental-strip-types tests/results.mjs
	node tests/numbers.mjs
	node tests/combinations.mjs
	node tests/bad-rows.mjs
	node tests/bad-row-pairs.mjs
	node tests/coverage-pairs.mjs
	node tests/windows.mjs
replay-checks: combinations
	cargo test -q --locked -p loxodrome-host --test pieces replay_ -- --ignored
piece-checks: host-bin
	node --experimental-strip-types tests/pieces.mjs

.PHONY: ci-rust ci-python ci-surveys ci-packages
ci-rust: measures check-docs lint-rust test-rust
# The debug host for the surveys is also what lox-rs needs.
ci-surveys: test-typescript test-text test-geometry test-random-rules test-command
ci-packages: test-frozen

# Only these groups have independent outputs. Each Python rule writes schema.json.
.PHONY: ci-hosts ci-engines ci-explain ci-replay
ci-engines: page/engine.wasm page/pieces.wasm

ci-hosts: types measures
	uv sync -q --locked
	uv run lox check --text tests/park
	$(MAKE) -j5 park-one park-two park-three park-sources ci-engines
	$(MAKE) wasm-checks
	$(MAKE) -j2 host-checks piece-checks

# Build only the inputs to each standalone comparison. The hosts above
# still exercise the complete park in all three languages.
explain_rules = post_near post_room chute_crossings
ci-explain: types measures
	uv sync -q --locked
	$(call park_modules,$(explain_rules))
	$(call park_rust,$(explain_rules))
	$(call park_scripts,$(explain_rules))
	.venv/bin/python -c 'from tests.test_explain import languages; languages()'

replay_rules = post_room chute_run
ci-replay: test-try test-profile
	$(MAKE) park-layout
	.venv/bin/python -c 'from tests.test_explain import stops; stops()'
	$(call park_modules,$(replay_rules))
	$(call park_rust,$(replay_rules))
	$(call park_scripts,$(replay_rules))
	$(MAKE) replay-checks

# pnpm keeps each global package in a folder of its own, so "pnpm root -g" is not enough for Node.
playwright = NODE_PATH="$$(pnpm list -g playwright --json | sed -n 's|^ *"path": "\(.*\)/playwright",*$$|\1|p'):$$NODE_PATH"
.PHONY: test-page
test-page: page ## Compare the page with Python in Chromium. Needs Playwright from pnpm add -g
	$(MAKE) -s show use=example/playground
	$(playwright) node tests/page.mjs
	$(playwright) node tests/report.mjs

.PHONY: bench bench-build
bench: bench-build ## Time opening, judging and one edit on three maps, native and WebAssembly
	node bench/run.mjs

bench-build: types measures page/engine.wasm
	@mkdir -p target/bench
	@uv sync -q --locked
	@$(schema) layout tests/park/schema.toml > target/bench/schema.json
	@$(call module,tests/park/rules/slide_gap.py,target/bench/slide_gap.wasm)
	@$(call module,tests/park/rules/post_clear.py,target/bench/post_clear.wasm)
	@$(call module,tests/park/rules/chute_steep.py,target/bench/chute_steep.wasm)
	@$(call rust,tests/park,post_near,target/bench/post_near.wasm)
	@$(call rust,tests/park,net_tested,target/bench/net_tested.wasm)
	@$(call script,tests/park,pit_size,target/bench/pit_size.wasm)
	cargo build -q --locked --release -p loxodrome-host --example maps

.PHONY: bench-swings
bench-swings: types measures ## Compare profile swings in three languages with a loop over readings
	$(call park_modules,chute_rises)
	$(call park_scripts,chute_rises)
	$(call park_rust,chute_rises)
	cargo build -q --locked --release -p loxodrome-host --example along
	uv run --locked python bench/along/swings.py

.PHONY: bench-along
bench-along: page/engine.wasm ## Time one question and five on a stream, against the loop over drawn places
	@for rule in bench/along/rules/*.py; do $(MAKE) -s --no-print-directory module rule=$$rule || exit 1; done
	cargo build -q --locked --release -p loxodrome-host --example along
	node bench/along/run.mjs

# The test opening of docs/flat-maps.md. These builds accept flat schemas, so they stay in a folder of their own, where
# no page, package or wheel is taken from.
flat = target/flat
# Beside that folder and not in it. CI caches target/flat without its loose files, so an environment there comes back
# without pyvenv.cfg. Its python is then the one of the system, and uv would change the packages of the system.
flat_venv = target/flat-venv
.PHONY: test-flat
test-flat: ## Check flat schemas in hosts built with the feature flat-maps, which no release has
	cargo test -q --locked --target-dir $(flat) -p loxodrome-engine --features flat-maps --lib flat
	cargo build -q --locked --target-dir $(flat) -p loxodrome-host --features flat-maps
	cargo build -q --locked --target-dir $(flat) -p loxodrome-profile --features flat-maps
	cargo build -q --locked --target-dir $(flat) --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine --features flat-maps
	UV_PROJECT_ENVIRONMENT=$(flat_venv) uv sync -q --locked --all-packages --no-install-workspace
	rm -rf $(flat)/wheels
	cd loxodrome && ../$(flat_venv)/bin/maturin build -q --locked --features flat-maps --target-dir ../$(flat) --out ../$(flat)/wheels
	uv pip install -q --python $(flat_venv) --no-deps --reinstall $(flat)/wheels/*.whl
	$(flat_venv)/bin/python -m pytest -q tests/flat.py

.PHONY: whole
whole: library test test-native ## Check the library, whole maps and checked pieces in all hosts
	.venv/bin/python -m tests.test_watch

.PHONY: test-piece-controls
test-piece-controls: ## Remove each safeguard in a private copy and check the test that fails
	uv run --no-sync python tests/piece_controls.py

.PHONY: test-package
test-package: page ## Pack the npm module, check its types and compare its reports with Python
	python3 .github/scripts/notices.py
	node tests/package.mjs

survey_rules = chute_drop chute_exit edging_close bench_lawn bench_drawn walk_peak
.PHONY: test-geometry
test-geometry: page/engine.wasm types ## Check the park survey with all three compilers and hosts
	cargo build -q --locked -p loxodrome-host
	$(schema) layout tests/survey/schema.toml > target/survey.json
	$(foreach name,$(survey_rules),$(call module,tests/survey/rules/$(name).py,target/$(name).py.wasm) && ) true
	$(foreach name,$(survey_rules),$(call rust,tests/survey,$(name),target/$(name).rs.wasm) && ) true
	$(foreach name,$(survey_rules),$(call script,tests/survey,$(name),target/$(name).ts.wasm) && ) true
	node tests/geometry.mjs
	node tests/table-search.mjs

# Give the Rust and TypeScript fixtures the Python defaults without putting
# a second set of settings beside a decorated rule.
notice_builds := test-text $(if $(filter tests/notices,$(use)),$(making))
$(notice_builds): private rule_settings = target/$(2).toml
$(notice_builds): target/notice_slow.toml target/notice_match.toml
target/notice_%.toml: tests/notices/rules/notice_%.py
	@mkdir -p target
	uv run -q --locked python -c 'from pathlib import Path; from loxodrome.rules.load import Use; Path("$@").write_text(Use(Path("tests/notices"), Path("$<")).rules[0].settings)'

.PHONY: test-text
test-text: page/engine.wasm types host-bin
	$(schema) layout tests/notices/schema.toml > target/notices.json
	$(foreach name,notice_slow notice_match,$(call module,tests/notices/rules/$(name).py,target/$(name).py.wasm) && ) true
	$(foreach name,notice_slow notice_match,$(call rust,tests/notices,$(name),target/$(name).rs.wasm) && ) true
	$(foreach name,notice_slow notice_match,$(call script,tests/notices,$(name),target/$(name).ts.wasm) && ) true
	node tests/text.mjs

# One implementation per language. Keep the compiled files apart too.
fixed = tests/frozen
fixtures = $(sort $(basename $(notdir $(wildcard $(fixed)/rules/*.toml))))
frozen = target/frozen

.PHONY: test-frozen
test-frozen: node_modules/.modules.yaml ## Build the frozen rules unchanged and check their examples and maps
	@mkdir -p $(frozen)
	@$(schema) typescript $(fixed)/schema.toml > $(fixed)/kinds.ts
	@uv sync -q --locked
	$(foreach name,$(fixtures),$(call rust,$(fixed),$(name),$(frozen)/$(name).rs.wasm,$(frozen)) && ) true
	$(foreach name,$(fixtures),$(call typescript,$(fixed),$(name),$(frozen)/$(name).ts.wasm,$(frozen)/$(name)) && ) true
	.venv/bin/python -m tests.frozen_rules

.PHONY: hunt-grid
hunt-grid: ## Compare the engine with a small rational reference using only Python 3.12+ and Rust
	@mkdir -p target/hunt
	python3 -m tests.hunt.vectors $(if $(long),--long) > target/hunt/grid.jsonl
	cargo test -q --locked -p loxodrome-engine --lib check_reference_drawings -- --ignored

.PHONY: hunt
hunt: hunt-grid measures page/pieces.wasm ## Compare park rules and generated rules in three hosts (long=1 for the full sweep)
	uv run -q --locked lox check --text tests/park
	cargo build -q --locked -p loxodrome-host --bin lox-judge $(if $(long),--release)
	uv run -q --locked python -u -m tests.hunt $(if $(long),--long)

.PHONY: since-release
since-release: measures ## Compare answers with the last release on PyPI, before the next one
	uv run -q --locked --with-editable './loxodrome[arrow]' python tests/since_release.py $(if $(first),--first $(first))

.PHONY: docs-site
docs-site: ## Build the Python manual without compiling Rust
	uv run --no-project --python 3.13 --with-requirements docs/python/requirements.txt sphinx-build -E -W -b html docs/python target/docs-site

.PHONY: docs-site-test
docs-site-test: docs-site ## Check the manual's links and run its examples with a fresh wheel
	uv run --no-project --python 3.13 --with-requirements docs/python/requirements.txt python docs/python/check.py
