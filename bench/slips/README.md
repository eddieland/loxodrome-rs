# What did the examples leave open?

Study protocol for the Python sources in tests/{park,plain}/rules.

* Keep the examples fixed. Change one decision in a rule at a time.
* Check the unchanged rule first. Count a slip only if the compiler accepts it.
* Separate example failures from build errors and from searches without a witness.
* Show a reviewer only disagreements on invented maps. A bounded search cannot
  establish that two rules agree everywhere.
* Rank by a stated judgement of author likelihood. Measure example coverage
  separately, so the ranking cannot change the score.

## Repeat from the checkout root

Use the toolchain in [CONTRIBUTING](../../CONTRIBUTING.md). These commands
import trusted sources. Only the park's invented schema and examples are used.

```sh
uv sync --locked --no-dev
make own-measures use=tests/park
uv run --no-sync python bench/slips/study.py tests/park/rules/chute_bend.py
uv run --no-sync python bench/slips/study.py > target/slips.tsv
uv run --no-sync python -m unittest discover -s bench/slips
```

Give one or more relative Python paths, or none for both sets. A single
path prints the page. Each source gets a text page and a JSON record under
`target/slips` (change with `--out`). The JSON keeps every attempted edit in
rank order, raw reduced maps, both full answers and search counts. A page
shows the first differing key on each reduced map. The original is on the
left. `verified` says whether reloading the proposed Python example actually
caught the edit while accepting the original. Keep the JSON coordinates for
exact replay. Projecting onto the example plane can change a rounding tie.
A blank result is no guarantee. The examples can miss a pass becoming
silence and the differential comparison can miss a moved pin.

## Decisions

* Work on a private copy made by fuzz. Stage the plain source in the park
  package so its kinds resolve, removing any namesake park settings there.
  Reimport for every edit. Use the repository's instrumented Python build
  and WebAssembly example runner. Time each rule from reading its source
  through checking proposed examples, excluding shared setup and output.
* Change only code reached by following local function names from `@rule`.
  This is a syntax study. It does not edit shared measurements, imported
  helpers, TOML, Rust or TypeScript. Keep a typed limit and its comparisons
  together. An omitted neighbour starts iteration one item late. An early
  return can disappear. Replace a literal Fail with Skip, or skip a whole
  check in a limit rule. Some such decisions are illegal and get rejected.
* Rank equality first because one character can change it. Then come
  endpoints and similar link names, neighbours, missing cases and unknowns,
  logic, units, extremes and explicit skips. The last changes are easier to
  spot when reading. This is a judgement, with source order breaking ties.
* Run the same Search as `lox fuzz --against` with just that comparison,
  changed module first, original second, zero tolerance, ordinary maps,
  `--seed 1 --cases 64` plus later exception probes. Both numbers are
  adjustable. Use a case budget without a wall clock cutoff. Stop at the
  first difference and shrink to a fixed point for that key and answer
  types. Then try the same reductions allowing the key and verdicts to
  change, keeping a difference in findings or gaps if there was one.
  This gives a local minimum. The generator need never visit the
  globally smallest witness.
