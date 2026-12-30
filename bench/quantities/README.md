# Quantity probes at 954d37f

Run from the checkout root. No change to a package or compiler. `sites.txt`
uses line numbers from this revision. The [study](../../docs/study-quantities.md)
separates edition choices from what works today.

## Does the spelling change the bits?

On x86-64 Linux with the repository nightly and wasm32-unknown-unknown,
Node 24.22.3, tsc 7.1.2 and Python 3.12.14 run `sh bench/quantities/probe.sh`.
Uses a scratch directory under target. Expected output includes

```text
expected `Length`, found `Slope`
expected `Length`, found `Option<Length>`
163 target/quantities/typed.wasm
1487 different raw grades using the old operation order
4124 pairs agree in Python, native Rust, TS and Wasm
```

The first two errors are deliberate. TypeScript must also reject both
calls (`@ts-expect-error`). The little classes stand in for generated
kinds. Production TypeScript already brands [quantities](../../typescript/rules.ts)
by name. Keep that brand even where two kinds have identical fields.
Use methods for arithmetic, `a.equals(b)`, `a.compare(b)` and a typed
comparator for sorting. Rust can implement checked division returning
`Result` or use a function taking the subject for an arithmetic gap.

Compare big-endian f64 hex for slope in mm/m, then its nearest whole
mm/m (ties away, integer zero becomes +0). Compare gap status for both
signed zero divisors. The NaN marker belongs only to this harness. A
real rule needs the arithmetic reason, subject and usual control flow.
4,096 seeded integral pairs, eight triples around ties or signed zero,
two zero runs and two order witnesses. Python supplies the reference,
Rust the shared object and Wasm, Node runs TS output and WebAssembly.
A byte comparison covers the **entire** stripped raw versus typed Rust
micro-module including both exports. Equal bytes give identical guest
instructions here. No inference about full module size or host time.

| Fall µm | Run µm | Today (mm / m) | (fall / run) × 1000 | (fall × 1000) / run |
| ---: | ---: | ---: | ---: | ---: |
| 500500 | 1000000 | 500.5 | 500.49999999999994 | 500.5 |
| 506506 | 1012000 | 500.49999999999994 | 500.49999999999994 | 500.5 |

The last row passes a 500 maximum today and fails in the last column
with the very same nearest step. In the first row Python also passes
today because `round` goes to even. The new operation could scale first
for **Slope** and keep ordinary `a / b` for a ratio. Do not rewrite one
into the other. These cases stay in the finite, small range. Require
finite intermediates and check overflow before conversion. The test
does not cover out-of-range casts, report encoding, geometry, compiled
Python or TS, browser integration or the engine's replay logic.

## What the existing compiler can do

* [Operations](../../compiler/src/check/values.rs) refuse quantity by
  quantity division and products. [Calls](../../compiler/src/check/calls.rs)
  select zero on a zero divisor for part_of. A safe ratio needs a checked
  divide. Preserve operand evaluation order and pending gaps.
* [Sum](../../compiler/src/check/loops.rs) takes a quantity seed. Lower a
  kind zero to the same constant. Keep its left fold even on Python versions
  with a compensated float sum. Keep stable full-value comparisons. Avoid
  comparator subtraction, unit conversions and pairwise tolerances.
* [The unit table](../../schema/src/layout.rs) allows scale factors from
  one up to but excluding 2⁵³ with at least one 1. Symbols begin with
  an ASCII letter, then letters, digits, underscore or slash. Use
  `[quantity.Slope]` with `units = { "mm/m" = 1, pct = 10 }`.
  A percent sign belongs in a label. Reject ambiguous generated aliases and
  [limit suffixes](../../engine/src/rule.rs). No affine units or automatic
  product inference from text. Additional tables change the layout digest.
* Keep counts integral. The primary count has an i64 slot. Where counts
  cross f64 or JS, use at most ±(2⁵³−1) for interoperable whole arithmetic,
  including intermediates. Distinguish TS whole and fractional expressions
  in the compiler. Leave fractional readings as f64. No fast math,
  reassociation or implicit snaps. Use the shared comparator for steps.

## Python surface and the first drafts

Use the repository's `uv sync --locked` environment for the Python
commands above and below. With Pyright on PATH, from the repository root

```sh
. .venv/bin/activate
python bench/quantities/examples.py
(cd bench/quantities && mypy --strict surface.py examples.py bits.py)
pyright --pythonpath "$PWD/.venv/bin/python" bench/quantities/*.py
mkdir -p target/quantities
sed 's/  # type: ignore.*//' bench/quantities/examples.py > target/quantities/mistakes.py
export PYTHONPATH="$PWD/bench/quantities"
MYPYPATH="$PYTHONPATH" mypy --strict target/quantities/mistakes.py
pyright --pythonpath "$PWD/.venv/bin/python" target/quantities/mistakes.py
```

The last two commands should fail six times each. Strict mypy 2.5.0 and
Pyright 1.1.414 both reject Length + Weight, Length + optional Length,
counting lengths in kg, supplying a length to a slope limit, adding one
and multiplying by a weight. A diagnostic the compiler could add is
“depth can be None. Check it before subtracting from height.” An absent
column or unknown cell remains a gap even if a known null would skip.

The experiment uses the library's `whole` and Length factors. It models
selected operations and the reading/limit pair in ordinary Python.
It cannot be imported into compiled rules. In particular, mypy rejected
widening inherited operator overloads on Quantity. The probe puts them
on the concrete kind. Generating leaf signatures would need a compatibility
test for old Quantity subclasses. No general unit algebra, settings parser
or geometry wrappers are implemented. See [both drafts](trial.txt).

## A real format 3 rule

With the same virtual environment active, `sh bench/quantities/guest.sh`
copies chute.grade into a temporary folder under target and builds both
versions with 0.1.0 and a minimal schema. The script spells out what
a compiler could emit for the new slope. Multiplication by a single
unit **after** construction keeps the fraction. Calling the constructor
on the result instead would snap it to a whole base unit.

```python
grade = (fall.count("um") * 1000) / chute.length().count("um")
return Measured(Slope(1, "mm/m") * grade)
```

| Native host, compiled Python | Module bytes | Own steps per thing | Engine questions |
| --- | ---: | ---: | ---: |
| Count, original formula | 2891 | 96.7 | 4.7 |
| Slope, explicit nearest suffix unit | 3237 | 95.7 | 4.7 |

Sizes include metadata. Costs are the estimates from `lox try` on
this fixture. Both passed three examples. On the map the dry low
chute passed (90) and high failed (898 at the origin). Wet gave
cannot_measure and missing gave missing_height. The new finding
also said mm/m. Watch agreed. Fuzz seed 17 finished 64 maps without
a reported discrepancy, covering 11/20 branch sides and no survey-edge
failure. This checks the lowering on one rule. The new syntax itself
does not compile today.
