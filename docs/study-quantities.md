# What should a slope read like?

| Park rule | Python today | One possible Python spelling |
| --- | --- | --- |
| [chute.grade](../tests/park/rules/chute_grade.py) | `Measured(round(fall.count("mm") / chute.length().count("m")))` | `reading(slope(fall, chute.length())).at_most(max_grade_mm_per_m)` |
| [chute.ends](../tests/park/rules/chute_ends.py) | `Measured(max(height - depth, mm(0))).at(end)` | `reading((height - depth).nonnegative()).at_most(max_fall_mm).at(end)` |
| [pit.size](../tests/park/rules/pit_size.py) | `Measured(round(pit.geometry.square_meters() * 100))` | `reading(pit.geometry.size()).at_least(min_size_dm2)` |
| [pit.sides](../tests/park/rules/pit_sides.py) | `longest = mm(0)` | `longest = Length.zero()` |
| [chute.run](../tests/park/rules/chute_run.py) | `chute.geometry.length().rounded("mm") < setting("min_run_mm", Length)` | `chute.geometry.length().nearest(mm(1)) < min_run_mm` |
| [net.tested](../tests/park/rules/net_tested.py) | `_net(tested_with=Weight(199_500, "g"))` | `_net(tested_with=g(199_500))` |
| [chute.shade](../tests/park/rules/chute_shade.py) | `turn = max(abs(turn_deg(0.0, whole)), abs(turn_deg(0.0, at_end)))`<br>`Measured(Angle(turn, "deg")).at(chute.end())` | `turn = max(abs(north.turn_to(whole)), abs(north.turn_to(at_end)))`<br>`reading(turn).at_most(max_turn_deg).at(chute.end())` |
| [chute.steep](../tests/park/rules/chute_steep.py) | `steep = round(fall.part_of(max(one.distance_to(next_one), mm(1))) * 1000)` | `grade = slope(fall, max(one.distance_to(next_one), mm(1)))`<br>`rank = grade.nearest(mm_per_m(1))` |

Proposed excerpts, not automatic rewrites. Keep the wet-chute gap, the sand check before subtraction and the wet doubling. Keep the closing side and first winning pin. In **steep**, compare ranks with `>`, starting with no winner. Retain that segment’s **unrounded** grade and both pins. At 700.1 then 700.4 mm/m, both rank 700. Taking the full maximum moves the pin.

### Three of those rules in the other languages

| | Today | Same choice |
| --- | --- | --- |
| [Grade TS](../tests/park/rules/chute_grade.ts) | `Math.round(fall.count("mm") / chute.length().count("m"))` | `reading(slope(fall, chute.length())).atMost(max_grade_mm_per_m)` |
| [Grade Rust](../tests/park/rules/chute_grade.rs) | `let grade = divide(fall.count("mm"), chute.length().count("m"), chute)?;`<br>`Ok(measured(checked_round(grade, chute)?))` | `Ok(reading(slope(fall, chute.length(), chute)?).at_most(s.max_grade_mm_per_m))` |
| [Ends TS](../tests/park/rules/chute_ends.ts) | `{ value: height.minus(depth).max(mm(0)), at: end }` | `reading(height.minus(depth).nonnegative()).atMost(max_fall_mm).at(end)` |
| [Ends Rust](../tests/park/rules/chute_ends.rs) | `Ok(measured((height - depth).max(mm(0.0))).at(end))` | `Ok(reading((height - depth).nonnegative()).at_most(s.max_fall_mm).at(end))` |
| [Size TS](../tests/park/rules/pit_size.ts) | `Math.round(pit.geometry.squareMeters() * 100)` | `reading(pit.geometry.size()).atLeast(min_size_dm2)` |
| [Size Rust](../tests/park/rules/pit_size.rs) | `Ok(measured(checked_round(pit.geometry().square_meters() * 100.0, pit)?))` | `Ok(reading(pit.geometry().size()).at_least(s.min_size_dm2))` |

<div style="break-before: page"></div>

## Which number does the limit see?

With [typed parameters](https://github.com/eddieland/loxodrome-rs/blob/6041110dd0f755840aee47e44303e17bdb7771ab/docs/study-verdicts.md) still open, this is one possible **new version** of grade. Its TOML says `max_grade_mm_per_m = 500`. The code names the [comparison](https://github.com/eddieland/loxodrome-rs/blob/7e3c7c2d3b9260009d59a1914b85b93c15ae6f9e/docs/study-rounding.md).

```python
def chute_grade(
    chute: Chute,
    max_grade_mm_per_m: Annotated[AtMost[Slope], Nearest(mm_per_m(1))],
) -> Result:
    if chute.is_wet:
        return Gap("cannot_measure", chute)
    fall = chute.geometry.height_at(chute.start()) - chute.geometry.height_at(chute.end())
    return reading(slope(fall, chute.length())).at_most(max_grade_mm_per_m)
```

The parameter keeps the TOML key visible. For a shorter body one could write `max_grade: Annotated[AtMost[Slope], In(mm_per_m), Nearest(mm_per_m(1))]`. Deriving the suffix saves words in the return but obscures the settings key.

A 500.4 mm fall over a measured metre passes. With `Full` it fails. A 500.5 mm fall fails either way. Keep the raw reading for replay. An edit to a limit rechecks it. A change to `min_run_mm: Annotated[Length, Input]` reruns **run**. Its local snap decides whether to read either height. Read exit first, then start, return `together(reading(start).at_most(max_start_mm), reading(end).at_most(max_end_mm))`. Both limits say `Nearest(mm(1))`. Keep one joint verdict. If the return stays as it is, use `Measured(slope(fall, chute.length()))` with the same comparison on the limit.

**Let the unit do two jobs.** Write `m(1) + mm(500)` and `d.count(mm)`. Generate callable symbols from each kind, qualify collisions (`Weight.kg`), escape keywords (`inch` for `in`) and retain `meters`. Use `sum(ds, Length.zero())`, `min(ds)`, `max(ds)`, `abs(a - b)`, `sorted(ds)`. Empty sum gives a length. Use `max(ds, default=None)` for a list that may be empty. Literal `0` cannot tell an empty sum its kind. A typed zero works for any unit. Keep ties stable, compare full values, fold left to right. `d.between(lo, hi)` includes the ends and `d.clamp(lo, hi)` clips to them. Reversed ends are an error.

**Name what needs a limit.** `mm(50) / m(1)` gives 0.05. `slope(mm(50), m(1))` prints “5 %” or “50 mm per m”. A share can equal 0.05 but cannot satisfy a slope limit. `a * b` for lengths gives `AreaSize` (`Area` is a drawing), `a / seconds(2)` gives Speed. Pace is the inverse, time per distance, say s/km. The park has no pace rule. In [search.recent](../example/nightly/rules/search_recent.py) two instants in seconds already subtract to an untyped age. Bearings wrap into [0°, 360°). A shortest turn lies in (−180°, 180°]. From 359° to 1° is +2°. Use a typed wrapper around the existing direction word for both bearings. Keep a missing direction absent.

**Where authors do extra work.** [Line inventory](../bench/quantities/sites.txt) across 100 park and 36 frozen implementations, guides and examples. Three park rules report measurements as counts. Two recur in frozen. Nine park lines extract counts, four just to order lengths. Sixty spell zero with a unit, including drawings. Three helpers make kg or degrees. [Six comparisons](../bench/quantities/precedents.md) suggest borrowing Pint and Astropy’s unit objects, F# and uom’s static checks, Swift’s display choice and Kotlin’s typed zero. Python can read `5 * m`. `m(5)` matches `mm(5)` and avoids precedence questions.

<div style="break-before: page"></div>

## What survived a try?

**One bit can change a verdict.** Start with a fall of 506506 µm over 1012000 µm. Divide in mm and m as today and the answer is 500.49999999999994. Scale first, `(fall_um * 1000) / run_um`, and it is 500.5. Nearest 1 mm/m against 500 goes from pass to finding. Even with identical bits, Python’s `round(500.5)` gives 500, JS and Rust give 501. JS rounds −500.5 to −500. A new slope needs one written operation order and one engine comparison.

**[Two first drafts](../bench/quantities/trial.txt).** One fresh agent per card, five tasks each. Both got conversion, empty sum and maximum, nullable depth and mixed units right. Today **4/5**. A temporary metre times a ratio lost the half at ±500.5 mm over 1 m. Proposed **5/5**. Its skip reason confused no sand with missing data. Scored by inspection with the tie calculations executed. Giving one reader a checked slope and moving rounding to the limit made the task easier. Human preference is open.

**[Python prototype](../bench/quantities/surface.py).** Strict mypy and Pyright caught all six [mistakes](../bench/quantities/examples.py), including Length + Weight and Length + optional Length. Mypy rejected wider overloads on today’s base class. The prototype uses separate concrete types. A compiler could add “Check depth for None before subtracting it from height.” Rust and TypeScript rejected both mixed and nullable addition.

**[Arithmetic probe](../bench/quantities/README.md).** Python, native Rust, TypeScript and Wasm in Node agreed bit for bit on 4,124 pairs including two gap signals. Scaling first changed 1,487 raw results against today’s grade formula. The typed and raw Rust kernels compiled to identical 163-byte Wasm. Browser parity and throughput remain unproved.

**[One compiled rule](../bench/quantities/README.md#a-real-format-3-rule).** A hand translation of grade using today's compiler and a schema-defined Slope kept all four outcomes. The finding now says 898 mm/m. The module grew from 2,891 to 3,237 bytes. Estimated guest steps per item fell from 96.7 to 95.7. Fuzz reached 11/20 branch sides.

### What could ship together?

1. **Library and compiler, format 3.** Generate unit symbols and concrete types from the schema. Weight gets grams and kilograms. Sand depth remains optional Length. A distinct Sand kind can add and compare with itself. Only declared products cross kinds. Keep `part_of` and its zero fallback for old rules. New division by zero leaves an arithmetic gap. Lower unit tokens to constants, operators to checked f64 operations and typed parameters to existing slots. TypeScript needs only methods such as `a.ratio(b)`. Wrap existing area and bearing words without snapping again.
2. **Engine.** Full and nearest one named unit already fit. Other positive steps need a new field, alignment checks across defaults, ranges, overrides and bands, and identical comparison on replay. Old readers must reject the field. Keep whole counts separate from fractional readings. Constructors and map input round once to base units. Arithmetic keeps fractions. Formatting belongs after judgement.
3. **Compatibility.** Keep [0.1.0](rule-stability.md) spellings, omission defaults, settings and archive semantics. [Format 4](../contract.md) is needed if an old field, omission or slot changes meaning. A changed core word also needs a core revision. Prefer new names. Rebuild after schema changes. Moving a count to a slope changes types, report units, profile keys and possibly verdicts. Check shade too. Dropping its old millidegree snap can flip a tie. Preview examples and maps across languages and hosts, including pins, gaps, passes, repeats, bounds and trials. Version accepted changes, update profiles and frozen tests, document repairs. Offer one opt-in rewrite after the owner settles the return.
