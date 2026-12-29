.DEFAULT_GOAL := help
WASM := target/wasm32-unknown-unknown/small
# Compile fixtures with the same command that builds a user's rule.
module = uv run -q --locked lox compile $(1) --out $(2)
# How many times the usual budget a rule may take: `budgets.toml` beside its schema. The folder, and what the rule says.
times = cargo run -q --locked -p loxodrome-schema -- times $(1)/schema.toml $(2)
# The same from a rule in Rust: the folder, the name of the file, and what to write.
# Trim the absolute OUT_DIR of generated kinds from panic locations in the ordinary module.
rust = cargo run -q --locked --bin $(notdir $(1))-says $(2) > $(or $(4),target)/$(2).rs.json \
	&& RULE=$(2) CARGO_PROFILE_RULE_TRIM_PATHS=all cargo build -q --locked --lib --profile rule --target wasm32-unknown-unknown -p $(notdir $(1)) \
	&& cargo run -q --locked -p loxodrome-schema -- finish $(1)/schema.toml $(or $(4),target)/$(2).rs.json $(1)/rules/$(2).toml $(dir $(WASM))rule/$(notdir $(1)).wasm $(3)
# A module of measurements in Rust, for rules in every language: the folder with the schema, and the name of its crate. It
# goes where rules, hosts and `lox-schema` look for it.
measures = cargo build -q --locked --lib --profile rule --target wasm32-unknown-unknown -p $(2) \
	&& cargo run -q --locked -p loxodrome-schema -- measures $(1)/schema.toml measures/lib.rs \
	  $(dir $(WASM))rule/$(subst -,_,$(2)).wasm $(1)/measures/$(2).wasm

# The same from a rule in TypeScript: `build.mjs` checks it and reads it, and the compiler of rules in Python does the
# rest. The folder, the name of the file, what to write, what the files between are called, and `--lines` or nothing.
schema = cargo run -q --locked -p loxodrome-schema --
typescript = $(schema) layout $(1)/schema.toml > $(4).schema.json && $(schema) python $(1)/schema.toml > $(4).kinds.py \
	&& node typescript/build.mjs $(4).schema.json $(1) $(1)/rules/$(2).ts $(4) \
	&& $(schema) fill $(1)/schema.toml $(4).said.json $(1)/rules/$(2).toml > $(4).ts.json \
	&& times=$$($(call times,$(1),$(4).ts.json)) \
	&& cargo run -q --locked -p loxodrome-compiler -- $(5) $(4).tree.json $(4).kinds.py $(4).ts.json $(3) $$times
script = $(call typescript,$(1),$(2),$(3),target/$(2))

# One rule: its folder, the name of its file, a map for that folder, and the crate with the measurements of its schema.
use = $(patsubst %/rules/,%,$(dir $(rule)))
ifeq ($(origin use),command line)
override use := $(patsubst %/,%,$(use))
endif
one = $(basename $(notdir $(rule)))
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
	uv run lox check example/playground
	uv run python -m example.judge example/data/playground.json || test "$$?" = 4

# The installed CLI owns discovery, checks, reports, output paths and comparisons.
# Only a checkout can build Rust, TypeScript and custom measurements.
lox = uv run -q --locked lox $(1) --make
on_map = $(if $(filter command line environment,$(origin map)),--map "$(map)") $(if $(json),--json)

.PHONY: try
try: ## Everything a machine can say about one rule: make try rule=FILE [map=FILE] [json=1]
	@$(call lox,try) "$(rule)" $(on_map)

.PHONY: module
module:
	@$(call lox,compile) "$(rule)"

.PHONY: own-measures foreign foreign-lines foreign-plain foreign-try
foreign-plain:
	@$(call rust,$(use),$(one),$(profiled).plain.wasm,$(profiling))
own-measures:
	@$(call measures,$(use),$(own))
foreign: $(if $(filter %.ts,$(rule)),kinds)
	@$(try$(suffix $(rule)))
foreign-try: profiled = $(trying)/$(one)
foreign-try: $(if $(filter %.ts,$(rule)),kinds)
	$(if $(filter %.rs,$(rule)),cargo clippy -q --locked -p $(notdir $(use)) --lib -- -D warnings && )$(lines$(suffix $(rule)))
foreign-lines: $(if $(filter %.ts,$(rule)),kinds)
	@$(lines$(suffix $(rule)))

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
	@for rule in $(all_rules); do $(MAKE) -s --no-print-directory module rule=$$rule use=$(use) || { echo "$$rule: not built, see above"; exit 1; }; done

.PHONY: judge
judge: ## Judge a map with all rules of a folder: make judge use=FOLDER [map=FILE] [profile=FILE] [json=1]
	@$(call lox,judge) "$(use)" $(on_map) $(if $(profile),--profile "$(profile)")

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

try.rs = cargo clippy -q --locked -p $(notdir $(use)) --lib -- -D warnings && $(call rust,$(use),$(one),$(trying)/$(one).wasm)
try.ts = $(call typescript,$(use),$(one),$(trying)/$(one).wasm,$(trying)/$(one))

# The same modules with names and lines in them: only to measure a rule, never for a host. Beside the last report lies
# the module that it was about, so that the next one says what changed.
profiling = target/profile/$(use)
profiled = $(profiling)/$(notdir $(rule))

.PHONY: profile
profile: ## Where a rule spends its time: make profile rule=FILE [map=FILE] [against=FILE] [json=1]
	@$(call lox,profile) "$(rule)" $(on_map) $(if $(against),--against "$(against)")

# In a folder of its own, because other flags mean that everything is built anew. The folders of this computer stay out.
cargo_home = $(abspath $(or $(CARGO_HOME),$(HOME)/.cargo))
lines_target = target/lines
# A watch's private target appears in the line table of generated kinds.
# Its random directory must not become part of the Wasm digest.
private_lines = $(if $(filter /%,$(lines_target)), --remap-path-prefix=$(lines_target)=./target/lines)
lines.rs = cargo run -q --locked --bin $(notdir $(use))-says $(one) > $(profiled).said.json \
	&& RULE=$(one) CARGO_PROFILE_RULE_DEBUG=line-tables-only RUSTFLAGS="--remap-path-prefix=$(CURDIR)=. --remap-path-prefix=$(HOME)=~ --remap-path-prefix=$(cargo_home)=.cargo$(private_lines)" \
	  cargo build -q --locked --lib --profile rule --target wasm32-unknown-unknown --target-dir $(lines_target) $(if $(explain),--features loxodrome-rules/explain) -p $(notdir $(use)) \
	&& cargo run -q --locked -p loxodrome-schema -- finish-lines $(use)/schema.toml $(profiled).said.json $(basename $(rule)).toml \
	  $(lines_target)/wasm32-unknown-unknown/rule/$(notdir $(use)).wasm $(profiled).wasm
lines.ts = $(call typescript,$(use),$(one),$(profiled).wasm,$(profiled),--lines)

# Watch has no consumer for a Rust rlib. Check the whole crate but only
# emit the selected guest and the code it calls. The native declaration can
# run alongside that build. The worker checks their common stamp and
# attaches the declaration before the host can load the module.
.PHONY: watch-rust watch-says watch-guest
watch-rust: watch-says watch-guest
	@cp $(lines_target)/wasm32-unknown-unknown/watch/$(notdir $(use)).wasm $(profiled).wasm
# This private declaration program never supplies line information.
watch-says:
	@CARGO_PROFILE_DEV_DEBUG=false cargo run -q --locked --bin $(notdir $(use))-says $(one) > $(profiled).said.json
watch-guest:
	@RULE=$(one) RUSTFLAGS="-Coverflow-checks=on -Cdebug-assertions=off --remap-path-prefix=$(CURDIR)=. --remap-path-prefix=$(HOME)=~ --remap-path-prefix=$(cargo_home)=.cargo$(private_lines)" \
	  cargo rustc -q --locked --lib --crate-type cdylib --profile watch --target wasm32-unknown-unknown --target-dir $(lines_target) -p $(notdir $(use))

.PHONY: test-profile
test-profile: ## Profile one rule in each language, and look for the names of its author
	fast=1 node tests/profile.mjs

node_modules/.package-lock.json: package-lock.json
	npm ci --no-audit --no-fund -s
	touch $@

.PHONY: kinds
kinds: node_modules/.package-lock.json
	@test ! -f "$(rule)" || $(schema) typescript $(use)/schema.toml > $(use)/kinds.ts

.PHONY: types
types: node_modules/.package-lock.json ## Print the kinds for TypeScript, and check the types of its rules
	for folder in $(patsubst %/schema.toml,%,$(wildcard */*/schema.toml)); do \
	  cargo run -q --locked -p loxodrome-schema -- typescript $$folder/schema.toml > $$folder/kinds.ts || exit 1; done
	node typescript/check.mjs tsconfig.json

.PHONY: measures
measures: ## Build the measurements that rules of the park call
	$(call measures,tests/park,park-measures)

# Both CI checks use the same prerequisite. In "make lint test" it runs once.
.PHONY: docs check-docs
# Rustdoc copies trait comments into the generated kinds. Their links need
# the rule pages on disk first. Cargo reuses all nine libraries in the second pass.
rustdoc = RUSTDOCFLAGS="$(RUSTDOCFLAGS) -D warnings" cargo doc --locked --lib --all-features --no-deps
docs: ## Build Rust reference pages in target/doc, including optional APIs
	$(rustdoc) -p 'loxodrome-*'
	$(rustdoc) --workspace
	@echo "Open target/doc/loxodrome_rules/index.html or target/doc/loxodrome_rs/index.html"

check-docs: docs
	uv run --no-project python .github/scripts/rustdoc.py
	RUSTDOCFLAGS="$(RUSTDOCFLAGS) -D warnings" cargo test --locked --workspace --features loxodrome-host/replay --doc -q

.PHONY: lint
lint: types measures check-docs ## Check format, lints and types
	cargo fmt --check
	cargo clippy -q --locked --all-targets -- -D warnings
	uv sync -q --locked
	uv run lox check example/playground
	uv run lox check tests/park
	uv run lox check tests/frozen
	uv run lox check tests/survey
	uv run lox check example/nightly
	uv run ruff check
	uv run ruff format --check
	uv run mypy

.PHONY: test
test: check measures check-docs ## Test distances, the engine, the compiler, and the example in Python
	uv run lox check tests/park
	cargo test -q --locked --features loxodrome-host/replay --tests
	uv run pytest -q

.PHONY: library
library: measures ## Check and test the Python package and loxodrome-rs: distances, and the types of loxodrome.rules
	cargo fmt --check --manifest-path loxodrome-rs/Cargo.toml
	cargo clippy -q --locked --all-targets --all-features --manifest-path loxodrome-rs/Cargo.toml -- -D warnings
	cargo test -q --locked --manifest-path loxodrome-rs/Cargo.toml
	cd loxodrome && uv sync -q --locked --all-extras --reinstall-package loxodrome && uv run codespell src tests README.md && uv run ruff check src tests \
	  && uv run ruff format --check src tests && uv run mypy && uv run --all-extras pytest -q
	uv run --locked --package loxodrome --all-extras pytest -q tests/test_table*.py tests/test_keep.py

.PHONY: test-try
test-try: ## Try one rule in each language, also where nobody built the measurements before
	rm -f tests/park/measures/park-measures.wasm
	$(MAKE) -s try rule=tests/park/rules/chute_drops.rs
	$(MAKE) -s try rule=tests/park/rules/chute_drops.ts
	$(MAKE) -s try rule=tests/park/rules/chute_drops.py
	$(MAKE) -s try rule=example/playground/rules/swing_room.py
	$(MAKE) -s judge use=example/playground/ | grep -x "findings: 1, without a verdict: 1, rules that stopped: 0"

.PHONY: test-typescript
test-typescript: types measures page/engine.wasm ## Hold compiled lines in TypeScript against what Node says of them: seconds
	cargo build -q --locked -p loxodrome-compiler -p loxodrome-schema
	node tests/typescript.mjs

.PHONY: page/engine.wasm
page/engine.wasm:
	cargo build -q --locked --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine
	cp $(WASM)/loxodrome_engine.wasm $@

.PHONY: page
page: types page/engine.wasm ## Build what the page needs, then open page/index.html from a server in this folder
	cargo run -q --locked -p loxodrome-schema -- layout example/playground/schema.toml > page/schema.json
	uv sync -q --locked
	$(call rust,example/playground,swing_room,page/swing_room.rs.wasm)
	$(call script,example/playground,swing_room,page/swing_room.ts.wasm)
	$(call module,example/playground/rules/swing_room.py,page/swing_room.py.wasm)

.PHONY: test-wasm
test-wasm: test-say-more test-try test-typescript page measures ## Judge the small map with what a page loads, in Node, and compare with Python
	cargo run -q --locked -p loxodrome-schema -- layout tests/park/schema.toml > target/park.json
	$(call module,tests/park/rules/net_tested.py,target/net_tested.py.wasm)
	$(call module,tests/park/rules/post_near.py,target/post_near.py.wasm)
	$(call module,tests/park/rules/post_passage.py,target/post_passage.py.wasm)
	$(call module,tests/park/rules/post_strip.py,target/post_strip.py.wasm)
	$(call module,tests/park/rules/post_load.py,target/post_load.py.wasm)
	$(call module,tests/park/rules/chute_ends.py,target/chute_ends.py.wasm)
	$(call module,tests/park/rules/chute_steep.py,target/chute_steep.py.wasm)
	$(call module,tests/park/rules/chute_band.py,target/chute_band.py.wasm)
	$(call rust,tests/park,chute_band,target/chute_band.rs.wasm)
	$(call script,tests/park,chute_band,target/chute_band.ts.wasm)
	$(call module,tests/park/rules/chute_run.py,target/chute_run.py.wasm)
	$(call module,tests/park/rules/pit_size.py,target/pit_size.py.wasm)
	$(call rust,tests/park,net_tested,target/net_tested.rs.wasm)
	$(call rust,tests/park,post_near,target/post_near.rs.wasm)
	$(call rust,tests/park,post_passage,target/post_passage.rs.wasm)
	$(call rust,tests/park,post_strip,target/post_strip.rs.wasm)
	$(call rust,tests/park,post_load,target/post_load.rs.wasm)
	$(call rust,tests/park,chute_ends,target/chute_ends.rs.wasm)
	$(call rust,tests/park,chute_steep,target/chute_steep.rs.wasm)
	$(call rust,tests/park,chute_run,target/chute_run.rs.wasm)
	$(call rust,tests/park,pit_size,target/pit_size.rs.wasm)
	$(call module,tests/park/rules/pit_sides.py,target/pit_sides.py.wasm)
	$(call rust,tests/park,pit_sides,target/pit_sides.rs.wasm)
	$(call module,tests/park/rules/chute_drops.py,target/chute_drops.py.wasm)
	$(call rust,tests/park,chute_drops,target/chute_drops.rs.wasm)
	$(call module,tests/park/rules/post_rope.py,target/post_rope.py.wasm)
	$(call module,tests/park/rules/slide_total.py,target/slide_total.py.wasm)
	$(call module,tests/park/rules/slide_late.py,target/slide_late.py.wasm)
	$(call module,tests/park/rules/chute_shade.py,target/chute_shade.py.wasm)
	$(call module,tests/park/rules/post_clear.py,target/post_clear.py.wasm)
	$(call module,tests/park/rules/chute_enters.py,target/chute_enters.py.wasm)
	$(call module,tests/park/rules/chute_turns.py,target/chute_turns.py.wasm)
	$(call rust,tests/park,post_rope,target/post_rope.rs.wasm)
	$(call rust,tests/park,slide_total,target/slide_total.rs.wasm)
	$(call rust,tests/park,chute_shade,target/chute_shade.rs.wasm)
	$(call rust,tests/park,post_clear,target/post_clear.rs.wasm)
	$(call rust,tests/park,chute_enters,target/chute_enters.rs.wasm)
	$(call rust,tests/park,chute_turns,target/chute_turns.rs.wasm)
	$(call rust,tests/park,post_doubles,target/post_doubles.rs.wasm)
	$(call rust,tests/park,post_stops,target/post_stops.rs.wasm)
	$(call rust,tests/park,post_keeps,target/post_keeps.rs.wasm)
	$(call script,tests/park,net_tested,target/net_tested.ts.wasm)
	$(call script,tests/park,post_near,target/post_near.ts.wasm)
	$(call script,tests/park,post_passage,target/post_passage.ts.wasm)
	$(call script,tests/park,post_strip,target/post_strip.ts.wasm)
	$(call script,tests/park,post_load,target/post_load.ts.wasm)
	$(call script,tests/park,chute_ends,target/chute_ends.ts.wasm)
	$(call script,tests/park,chute_steep,target/chute_steep.ts.wasm)
	$(call script,tests/park,chute_run,target/chute_run.ts.wasm)
	$(call script,tests/park,pit_size,target/pit_size.ts.wasm)
	$(call script,tests/park,pit_sides,target/pit_sides.ts.wasm)
	$(call script,tests/park,chute_drops,target/chute_drops.ts.wasm)
	$(call script,tests/park,post_rope,target/post_rope.ts.wasm)
	$(call script,tests/park,slide_total,target/slide_total.ts.wasm)
	$(call script,tests/park,chute_shade,target/chute_shade.ts.wasm)
	$(call script,tests/park,post_clear,target/post_clear.ts.wasm)
	$(call script,tests/park,chute_enters,target/chute_enters.ts.wasm)
	$(call script,tests/park,chute_turns,target/chute_turns.ts.wasm)
	$(call script,tests/park,post_doubles,target/post_doubles.ts.wasm)
	$(call script,tests/park,post_stops,target/post_stops.ts.wasm)
	$(call script,tests/park,post_fills,target/post_fills.ts.wasm)
	$(call script,tests/park,post_counts,target/post_counts.ts.wasm)
	$(call module,tests/park/rules/post_room.py,target/post_room.py.wasm)
	$(call rust,tests/park,post_room,target/post_room.rs.wasm)
	$(call script,tests/park,post_room,target/post_room.ts.wasm)
	$(call module,tests/park/rules/chute_grade.py,target/chute_grade.py.wasm)
	$(call rust,tests/park,chute_grade,target/chute_grade.rs.wasm)
	$(call script,tests/park,chute_grade,target/chute_grade.ts.wasm)
	node tests/wasm.mjs
	node tests/along.mjs
	node tests/when.mjs
	node tests/page-profile.mjs
	node tests/mistakes.mjs

say_more = post_tether slide_offset chute_crossings chute_surveys post_depth frame_posts frame_sheet post_pair post_apron chute_bare
.PHONY: test-say-more
test-say-more: types measures
	$(foreach name,$(say_more),$(call module,tests/park/rules/$(name).py,target/$(name).py.wasm) && ) true
	$(foreach name,$(say_more),$(call rust,tests/park,$(name),target/$(name).rs.wasm) && ) true
	$(foreach name,$(say_more),$(call script,tests/park,$(name),target/$(name).ts.wasm) && ) true

.PHONY: test-random-rules
test-random-rules: node_modules/.package-lock.json page/engine.wasm page/pieces.wasm ## Compare generated rules in three languages [seed=0 count=48]
	uv sync -q --locked
	cargo build -q --locked -p loxodrome-schema -p loxodrome-compiler
	$(if $(CI),timeout 120s) node tests/random_rules/run.mjs $(if $(count),$(or $(seed),0) $(count),$(seed))

.PHONY: test-native
test-native: test-wasm test-geometry test-profile page/pieces.wasm test-random-rules ## Judge with the same modules outside of a browser, and compare with Python
	.venv/bin/python -m tests.test_explain
	cargo build -q --locked -p loxodrome-host
	node tests/native.mjs
	node --experimental-strip-types tests/results.mjs
	node tests/numbers.mjs
	.venv/bin/python -m tests.test_combinations > target/combinations.json
	node tests/combinations.mjs
	node --experimental-strip-types tests/pieces.mjs
	node tests/bad-rows.mjs
	node tests/bad-row-pairs.mjs
	node tests/coverage-pairs.mjs
	node tests/windows.mjs
	cargo test -q --locked -p loxodrome-host --test pieces replay_ -- --ignored

.PHONY: test-page
test-page: page ## Compare the page with Python in Chromium. Needs Playwright, installed globally
	$(MAKE) -s show use=example/playground
	NODE_PATH=$$(npm root -g):"$$NODE_PATH" node tests/page.mjs
	NODE_PATH=$$(npm root -g):"$$NODE_PATH" node tests/report.mjs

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

.PHONY: bench-along
bench-along: page/engine.wasm ## Time one question and five on a stream, against the loop over drawn places
	@for rule in bench/along/rules/*.py; do $(MAKE) -s --no-print-directory module rule=$$rule || exit 1; done
	cargo build -q --locked --release -p loxodrome-host --example along
	node bench/along/run.mjs

.PHONY: page/pieces.wasm
page/pieces.wasm: ## The page engine with the calls for cutting and joining
	cargo build -q --locked --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine --features pieces
	cp $(WASM)/loxodrome_engine.wasm $@

.PHONY: whole
whole: library test test-native ## Check the library, whole maps and checked pieces in all hosts
	.venv/bin/python -m tests.test_watch

.PHONY: test-piece-controls
test-piece-controls: ## Remove each safeguard in a private copy and check the test that fails
	uv run --no-sync python tests/piece_controls.py

.PHONY: test-package
test-package: page ## Pack the private npm module, check its types and compare its reports with Python
	python3 .github/scripts/notices.py
	node tests/package.mjs

.PHONY: test-geometry
test-geometry: page/engine.wasm types ## Check the park survey with all three compilers and hosts
	cargo build -q --locked -p loxodrome-host
	$(schema) layout tests/survey/schema.toml > target/survey.json
	$(call module,tests/survey/rules/chute_drop.py,target/chute_drop.py.wasm)
	$(call module,tests/survey/rules/chute_exit.py,target/chute_exit.py.wasm)
	$(call rust,tests/survey,chute_drop,target/chute_drop.rs.wasm)
	$(call rust,tests/survey,chute_exit,target/chute_exit.rs.wasm)
	$(call script,tests/survey,chute_drop,target/chute_drop.ts.wasm)
	$(call script,tests/survey,chute_exit,target/chute_exit.ts.wasm)
	node tests/geometry.mjs

# One implementation per language. Keep the compiled files apart too.
fixed = tests/frozen
fixtures = $(sort $(basename $(notdir $(wildcard $(fixed)/rules/*.toml))))
frozen = target/frozen

.PHONY: test-frozen
test-frozen: node_modules/.package-lock.json ## Build the frozen rules unchanged and check their examples and maps
	@mkdir -p $(frozen)
	@$(schema) typescript $(fixed)/schema.toml > $(fixed)/kinds.ts
	@uv sync -q --locked
	$(foreach name,$(fixtures),$(call rust,$(fixed),$(name),$(frozen)/$(name).rs.wasm,$(frozen)) && ) true
	$(foreach name,$(fixtures),$(call typescript,$(fixed),$(name),$(frozen)/$(name).ts.wasm,$(frozen)/$(name)) && ) true
	.venv/bin/python -m tests.frozen_rules

.PHONY: hunt-grid
hunt-grid: ## Compare the engine with a small rational reference using only Python 3.10+ and Rust
	@mkdir -p target/hunt
	python3 -m tests.hunt.vectors $(if $(long),--long) > target/hunt/grid.jsonl
	cargo test -q --locked -p loxodrome-engine --lib check_reference_drawings -- --ignored

.PHONY: hunt
hunt: hunt-grid measures ## Compare park rules and generated rules in three hosts (long=1 for the full sweep)
	uv run -q --locked lox check tests/park
	cargo build -q --locked -p loxodrome-host --bin lox-judge $(if $(long),--release)
	cargo build -q --locked --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine --features pieces
	uv run -q --locked python -u -m tests.hunt $(if $(long),--long)

.PHONY: docs-site
docs-site: ## Build the Python manual without compiling Rust
	uv run --no-project --python 3.12 --with-requirements docs/python/requirements.txt sphinx-build -E -W -b html docs/python target/docs-site

.PHONY: docs-site-test
docs-site-test: docs-site ## Check the manual's links and run its examples with a fresh wheel
	uv run --no-project --python 3.12 --with-requirements docs/python/requirements.txt python docs/python/check.py
