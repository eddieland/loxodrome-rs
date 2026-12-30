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

Excerpts. Keep the wet-chute gap, the sand check before subtraction and the wet doubling. Keep the closing side and first winning pin. In **steep**, compare ranks with `>`, starting with no winner. Retain that segment’s **unrounded** grade and both pins. At 700.1 then 700.4 mm/m, both rank 700. Taking the full maximum moves the pin.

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

A 500.4 mm fall over a measured metre passes. With `Full` it fails. A 500.5 mm fall fails either way. Keep the raw reading for replay. A change to a limit rechecks it. A change to `min_run_mm: Annotated[Length, Input]` reruns **run**. Its local snap decides whether to read either height. Read exit first, then start, return `together(reading(start).at_most(max_start_mm), reading(end).at_most(max_end_mm))`. Both limits say `Nearest(mm(1))`. Keep one joint verdict. A constructor-based return could take the same quantities unchanged.

**Let the unit do two jobs.** Write `m(1) + mm(500)` and `d.count(mm)`. Generate callable symbols from each kind, qualify collisions (`Weight.kg`), escape keywords (`inch` for `in`) and retain `meters`. Use `sum(ds, Length.zero())`, `min(ds)`, `max(ds)`, `abs(a - b)`, `sorted(ds)`. Empty sum gives a length. Guard empty extrema. Literal `0` cannot tell an empty sum its kind. A type-wide zero works even for a new unit. Keep ties stable, compare full values, fold left to right. `d.between(lo, hi)` includes the ends and `d.clamp(lo, hi)` clips to them. Reversed ends are an error.

**Name what needs a limit.** `mm(50) / m(1)` gives 0.05. `slope(mm(50), m(1))` prints “5 %” or “50 mm per m”. A share may be the same number. It cannot fill a slope slot. `a * b` for lengths gives `AreaSize` (`Area` is a drawing), `a / seconds(2)` gives Speed. Pace is the inverse, time per distance, say s/km. No park pace turned up. Give a bearing a range [0°, 360°), a turn (−180°, 180°]. From 359° to 1° is +2°. Keep a missing direction absent. Wrap only bearings.

**Where the pressure is.** [Line inventory](../bench/quantities/sites.txt) across 100 park and 36 frozen implementations, guides and examples. Only three park rules make a physical count (two frozen). Park including measurements has nine lines extracting numbers, four for ordering alone, 60 spelling zero including drawings, three homemade unit constructors. [Six comparisons](../bench/quantities/precedents.md) suggest borrowing Pint and Astropy’s unit objects, F# and uom’s static checks, Swift’s display choice and Kotlin’s typed zero. Python can read `5 * m`. Only `m(5)` matches `mm(5)` and avoids precedence questions.
