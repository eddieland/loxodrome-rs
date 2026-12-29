# Reproduce the comparison study

Run from the repository root on the study branch with the toolchain in [CONTRIBUTING.md](../../CONTRIBUTING.md).
All inputs are invented. The diagnostic judge writes **every returned value and key** to stderr. Use only local test data.
There are no changes to the installed API. A through E below are counterfactuals on returns, after any rounding inside a rule.

```sh
uv sync --locked
uv pip install --target target/rounding-deps geographiclib==2.1 mpmath==1.3.0
export PYTHONPATH=.:target/rounding-deps
export CARGO_PROFILE_DEV_DEBUG=0
make measures types page/engine.wasm
make park-rust park_rs='post_keeps post_tether'
make park-sources park_py='' park_ts='post_tether post_counts post_doubles post_fills post_stops'
d=bench/rounding
.venv/bin/python "$d/trace.py"
.venv/bin/python "$d/modules.py"
.venv/bin/python "$d/geometry.py"
node "$d/geometry.mjs"
node "$d/turn.mjs"
.venv/bin/python "$d/corpus.py"
.venv/bin/python "$d/score.py"    # add --preview to print affected occurrences
.venv/bin/python "$d/migrate.py"
.venv/bin/python "$d/vectors.py"
.venv/bin/python "$d/hosts.py"
.venv/bin/python "$d/review.py" --audit tests/park tests/frozen > "$d/audit.csv"
```

To rescore the committed observations alone use Python 3.12 with mpmath 1.3.0 and run `score.py`.
For a trusted set of modules, try the following read-only comparison after the build.
Use matching layouts and measurement modules, with settings already filled. Add `--profile PATH` for each profile.

```sh
.venv/bin/python bench/rounding/review.py target/rounding/park/schema.json tests/park/three.json \
  target/rounding/park/*.wasm tests/park/measures/park-measures.wasm
```

## Data dictionary

* `trace.py` extracts HEAD under target, adds a second reading conversion with scale intact to the native judge and records the real verdict alongside it. `observations.jsonl.gz` has one JSON array per occurrence. Fields are source, key, slots, ends, bound (+1 lower, −1 upper, 0 none), actual verdict and optional design [offset in µm, first pin, second pin]. Each slot gives name, unit, direction (+1 max), strict, exact, raw base value and factor. Each end contains possible assignments, each assignment one [setting, optional upper] or null (off) per slot. Repeated-looking rows include both example orders. `inventory.json` includes missing tables, gaps and faulty fixture diagnostics. The judge checks examples before each map. Retain examples once per package, both orders, and actual comparisons only. Never count a skipped call, a read gap or an abandoned result as a pass. Use one implementation per stem, preferring Python. Try the five deliberate non-Python fault fixtures separately on three.json and random-0-0. Use default host budgets. Four stop on both, post.fills completes on three.json only. Include trials. Park maps include two extra reviews of three.json. Six random maps per package each have 60 isolated pairs and 12 each of slides, nets, pits and groups of three chutes. Origins are 0°, 60° and 89° with two seeds each. See `corpus.py` for the exact offsets.
* `scores.csv` groups by package, set, then rule. P passes, F findings, G no verdict. Changed means different from A, including gaps. Right means matching the reference including gaps. Wrong pass means P instead of F, false alarm F instead of P. Open to decided counts resolved reference gaps. Rename only applies to the synthetic mm/cm rows. `changes.csv` keeps every disagreement. `audit.csv` is a deliberately broad Python AST scan, including nonnumeric comparisons. It cannot see through imports or prove which path ran.
* `compare.py` applies the same choice under all selector cases. A uses actual modes. B uses full. C writes a 500 µm allowance on **every** length, even the tether, retaining strictness at the shifted edge. D tests a closed interval of ±160 µm for lengths except ±0.5 µm for chute.run, ±0.01° for angles, ±0.5 g for weight. These guesses test sensitivity. Two short endpoints can move about 2 × 79 µm plus plane snaps. The model cannot bound arbitrary rule arithmetic, even a survey in mm may have lost more before import. E requires an entry in `choices.json` for each compared quantity. The choices are invented, independent of the suffix. Counts remain whole. `edges.csv` includes D with both explicit tie resolutions. `explain.jsonl` shows proposed evidence for the six senses. No new report fields ship.
* The full oracle enumerates rational cells at all thresholds and between them for bounded readings, and takes the Cartesian product of complete selector choices across ends. It treats the returned binary64 as an exact rational, with integral factors here. It does not independently validate selector discovery, missing rows or rule algorithms. For 360 random park post.pair comparisons the pins oracle independently projects each endpoint and compares integer squared distance with 10¹². Intent uses the sign of the designed integer offset before geodesic generation. Drawn equal is the zero-offset subset. Frozen uses the same random maps, so do not pool the samples as independent evidence.
* `stages.csv` records 64 bearings per latitude and length. Two WGS84 direct geodesics of length L leave one point 60° apart. Compare with the ideal flat drawing in geodesic polar coordinates. Distance is the first radius. Width is paired gap halfway along the two spokes. Area is the triangle. Angle is first bearing. Share is the fraction with gap strictly below L/2. Count is one possible post within L. Height is the halfway interpolation from zero to a perturbed L encoded to whole mm by the generator. Depth passes that same target as a fractional mm property. Each row shows target, continuous tangent projection or scaled input, nanodegree pins, snapped plane or stored base unit, engine result and optional conversions. Use circular differences for bearings. GeographicLib outputs binary64. `plane.py` uses 48 decimal digits and nearest integer at the grids (ties to even, no deliberate half cases). Projection includes direct solver noise. These are sampled deviations, not guaranteed bounds or geodesic polygon areas.
* In `errors.csv` the first four steps are incremental, overall compares engine with target. Manual mm and direct cm each compare with the measurement. Twice compares mm then cm against direct cm. For angles use the park constructor in millidegrees then nearest degree. For area and share use Python round to hundredths (ties to even), already counts at comparison. `radius.csv` gives both pins, membership one binary64 step below, at and above the measured distance and line length by chord. `hosts.json` checks returned report values in hexadecimal mm across hosts, plus the kept snapshot and a second rule. `scalar.txt` checks the separate scalar prototypes on engine evidence and signed boundary cases. These do not install the new policies in the hosts.

* `migrate.py` records each observed policy in `pinned.json`, checks it against A, then expresses thresholds and band ends in µm, millidegrees or grams. Logical IDs stay fixed. This isolates suffix changes at comparison time. A real source rename needs a consistent rewrite of settings, ranges, profiles and shared numbers. A coarser independent step can invalidate an old profile range. `aligned` in `compare.py` tests that constraint separately. No migration edits source.

Base 954d37f on main. I reviewed the preview at 564fbfb. Neither the checkout nor origin provided `rules/exact-edge` during the study. Recheck its example requirements before implementing a change. The prototype never modifies either rules branch.
