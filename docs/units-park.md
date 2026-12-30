# Comparing quantities on the park maps

The [original rules](../tests/park/rules) stay at version 1. Their
[plain checks](../tests/units/rules) are version 2. Rebuild a profile with
the new version and names before comparing it with the old one.

| Rule | What changes in version 2 |
| --- | --- |
| `chute.grade` | Replace the rounded integer `max_fall_mm_for_each_m` with `max_grade_mm_per_m`. Keep the raw slope until comparison. |
| `chute.ends` | Compare the remaining height with `Length.zero()` before checking `max_fall_mm`. |
| `pit.size` | Keep `min_size_dm2` and give it type `AreaSize`. Use the polygon's plan area. |
| `pit.sides` | Start with `Length.zero()`. Keep the first longest side, including the closing side. |
| `chute.steep` | Use the same new grade key. Rank segments by whole mm/m, keeping the first of a tie, its full reading and both pins. |

[The report test](../tests/test_units_park.py) runs both editions on every
JSON map under `tests/park`. Compare Python with Wasm within each edition,
then compare verdicts across editions. Different rule versions, units,
limit names and build digests are intentional.

All 12 maps agreed. For the five rule IDs the reports contain 14 passes,
11 findings and 78 gaps. Finding values, severity, pins and shown places
match. Python and Wasm agree on each edition's pass readings, findings,
gaps, missing data, trials and notes. Rebuilding all 40 unchanged park
rules against `6cf9a4a` and this branch gave byte-identical declarations,
Wasm modules and Python reports with passes recorded. With the park
measurements loaded, the compiled host also returned byte-identical
JSON and text on all 12 maps.

Standalone Python lengths print in metric units with enough digits to
recover the reading. The [judge](../engine/src/judge/verdict.rs) writes
a finding in its limit's unit. That includes old limits in feet or inches
and the empty unit of old integer readings such as `chute.grade`.
Changing those units would change old report bytes. The existing
[explanation printer](../loxodrome/src/loxodrome/rules/explain/text.py)
also keeps its compact rendering for non-exact readings.

All three new chute checks read heights through the plain
[`height_at` function](../loxodrome/src/loxodrome/rules/rule.py).
The two grade rules already subtract heights. The comparison copy of
`chute.ends` uses `.above_datum()` to reproduce the old reading.
See [the corrected rule](heights.md) for a surveyed landing.

## The two half steps

[The boundary test](../tests/test_units_build.py) uses the same invented
chute arithmetic as the [study](https://github.com/eddieland/loxodrome-rs/blob/study/quantities/docs/study-quantities.md).
The maximum is 500 mm per m.

| Fall µm | Run µm | Old reading and verdict | Scale first, then round |
| ---: | ---: | --- | --- |
| 506506 | 1012000 | 500.49999999999994 → 500, pass | 500.5 → 501, fail |
| 500500 | 1000000 | 500.5 → 500, pass | 500.5 → 501, fail |

Both exact fractions are 500.5 mm per m. Converting the two lengths
separately loses the half in the first row. In the second, Python's
`round` chooses the even integer. Multiplying the fall in µm by 1000
before dividing by the run in µm preserves both halves here. The named
unit step rounds halfway values away from zero. This also applies to
negative readings. An ordinary ratio still divides the two lengths directly.

[The arithmetic test](../tests/test_units_bits.py) compares 4,124 pairs
from the study. It reads the binary64 bits of the raw slope, the
rounded slope and the fall recovered by `grade.over(run)` directly
from the compiled module. The last operation multiplies the slope in
mm/m by the run in µm before dividing by 1000. Both hosts preserve
the fractions and give an arithmetic gap for either signed zero divisor.
All pairs agree.

[Range checks](../tests/test_units_range.py) send the same out-of-range
readings to Python and the compiled host. Build `page/engine.wasm` first
to run them on the page engine in Node too. The limit applies to the
base count before a bearing wraps. Whole nanodegrees make opposite
directions exactly half a turn apart. Bearings are local to the new
rules and change no stored measurement or old park module.

## What format 4 needs

Format 3 carries exact comparison or one whole unit of the limit name.
It cannot distinguish a 5 mm step from a 1 mm step. Give each limit an
explicit positive step in its named unit, preserving fractional steps
without rounding the step itself to a whole count. Keep exact comparison
distinct. Apply the same step to both ends of a band. Validate defaults,
range ends, shared values, exceptions and profile overrides for alignment.
Keep the raw reading for replay. Compare and report with the same
half-away rounding on every host. Preserve the meaning of old omissions
and reject the new format on readers that cannot implement it.

## Landing after verdicts

A trial merge with `next/verdicts` at `ba8856a4` found six files to reconcile.

| File | What to keep |
| --- | --- |
| `compiler/src/declare.rs` | Resolve declared quantities for limits, keeping the case for a plain rule without a limit. |
| `compiler/src/plain.rs` | Check kind and unit before emitting the format 4 step in the limit's named unit. |
| `compiler/src/world.rs` | Keep both sets of Python imports, including the free function `area`. |
| `loxodrome/src/loxodrome/rules/build.py` | Keep the checks for emitting returns and the advice for wrong operators. |
| `loxodrome/src/loxodrome/rules/plain.py` | Check kind and unit in Python too. Apply the declared step and check alignment of ranges and exceptions. |
| `docs/plain-checks.md` | Use the format 4 examples and the unit suffix rules. |

That revision of verdicts accepts positive **whole** steps. Fractional
steps in the named unit still need support. Replace the format 3 checks
in [the build tests](../tests/test_units_build.py) at integration.
Test a 5 mm step and a fractional step against the same readings on
each host, including halfway values and profile overrides.

## Five lines for the other languages

1. TypeScript can brand each quantity and type `m(5)` and `d.count(mm)` with the same unit object.
2. Use `a.ratio(b)`, `a.area(b)`, `a.speed(t)` and `slope(a, b).over(run)` with checked divisors.
3. Rust can use newtypes, `m(5.0)` and `d.count(MM)`.
4. Implement length products with `Mul` and checked division with `Result`. Both languages keep bearings separate from turns.
5. Both use binary64 `(fall_um * 1000) / run_um` and give an arithmetic gap for either signed zero.

## Compile time

On this Linux x86-64 workspace with CPython 3.12 and the release extension,
[the compiler benchmark](../bench/units.py) took **98.08 ms before and
98.30 ms after** for all 40 unchanged Python park rules. For just the
five conversions, the originals at `6cf9a4a` took **11.82 ms** and the new rules
at `d0ec95a`, before the range and bearing fixes, took **11.77 ms**. The ranges overlap in both comparisons.

Time the compiler call and output writes with the declarations already
prepared. Leave out loading, type checking, judging and the first build.
Use the same checkout directory and swap the release extension and library
between runs. Each figure is the median of six runs, each reporting the
median of 11 warm builds. Alternate which version goes first in each pair.
