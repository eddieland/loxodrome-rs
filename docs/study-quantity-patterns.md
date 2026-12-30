# Which patterns for quantities are worth taking?

Loxodrome judges maps by small rules, and a rule compares a reading such as a length with a limit ([plain checks](plain-checks.md)).
A quantity is a number that knows its unit, and libraries for it have existed long enough to [take things back](#what-the-libraries-took-back).
They agree that a number comes out only with a named unit, as Temporal says: ["There is no default"](https://github.com/tc39/proposal-temporal/blob/b22a34546251139a9782f1bbd898687660b28f00/docs/duration.md?plain=1#L542).
They also learned that a place is no distance, so mp-units [no longer takes an altitude for a height](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/blog/posts/2.6.0-released.md?plain=1#L344-L348), and our own park has [two rules](#1-a-height-is-a-place) with that mistake.
Most of today's picks for `next/units` hold, and this page says what to add, what to change and what to leave out.

Read on 30 December 2026: sources and docs at the linked commits, issues as they stood. `next/units` is meant at 5067c60. "Ran" means tried here.
[The probes](../bench/quantity_patterns/README.md) pass strict mypy and Pyright. An [earlier study](https://github.com/eddieland/loxodrome-rs/blob/study/quantities/docs/study-quantities.md) covers slopes and rounding.

## What contradicts a pick?

**"Distances" is one type too few.** A height above the datum and a drop are both `Length` today. The evidence for a second type is strong, from other libraries and from our own park. See [pattern 1](#1-a-height-is-a-place).

**One `Angle` for bearings and turns is one too few as well.** On `next/units`, `deg(350) < deg(10)` is false and `deg(350) + deg(20)` is 370° (ran). See [pattern 2](#2-a-bearing-is-a-place-on-a-circle).

**`m(5)` and `5 * m` both: mild evidence, in both directions.**
Kotlin replaced `5.seconds` by a factory, since extensions were ["not that great for numbers stored in variables"](https://github.com/JetBrains/kotlin/pull/4119#issuecomment-833324853), and thought both would be ["an overkill"](https://github.com/Kotlin/KEEP/issues/190). After feedback [`5.seconds` came back](https://github.com/JetBrains/kotlin-web-site/blob/master/docs/topics/whatsnew/whatsnew16.md).
mp-units has only `5 * m`. It required parentheses, [dropped that as too verbose](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/blog/posts/b%C3%BAzios-2026-report.md?plain=1#L244-L246), and still has the trap that `60 * km / 2 * h` is no speed.
Keep both, but let every page, message and example write `m(5)`. It is a call, so it has no precedence. Our trap is `width / 2 * m`. Both checkers refuse it, and pattern 6 gives it a message.

**`length / length` as a plain number is contested. Keep it.**
mp-units went back on it, since it was ["really bad for generic programming"](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/getting_started/faq.md?plain=1#L233-L234). Au answers that the only way to mimic a number is ["to return one"](https://github.com/aurora-opensource/au/blob/6190171e79604688b7b4739fdea3d8e9eed0162b/docs/discussion/concepts/dimensionless.md?plain=1#L39).
The harm elsewhere is a leftover scale: in Astropy, [`(1 m / 1 km).value` is 1](https://github.com/astropy/astropy/blob/424b0093652dc2f028cf1b7fa17e96b7430e1181/docs/units/quantity.rst?plain=1#L293). We store one base unit, so `m(1) / km(1)` is 0.001 (ran). A rule has no generic code either.

**Nothing contradicts** `count(mm)`, the named slope, built-in areas and speeds, or a bare number that only multiplies or divides. Say "divides by": Swift also compiles [`10 / length`](https://github.com/swiftlang/swift-corelibs-foundation/blob/a8b50edda6d730571f491f5889bace2c6d4fece4/Sources/Foundation/Measurement.swift#L176) and answers with a length. `next/units` refuses it (ran).

## Ten patterns, the best first

"All" means Python, TypeScript and Rust. Signatures of rules stay as in plain checks.

### 1. A height is a place

```python
height = height_at(chute, end) * 2                       # today, as in chute.ends
drop = (height_at(chute, end) - height_at(kerb, foot)) * 2   # with it
```

Two heights give a `Length`. A height and a length give a height. Nothing else works, and `.above_datum()` is the named way out.

- **Evidence.** `datetime` and `timedelta` do this, and both checkers refuse to add two datetimes (ran). mp-units had to split altitude, height and depth (above). Kotlin kept instants apart, fearing it is ["too easy to mix two timestamps"](https://github.com/Kotlin/KEEP/blob/a421a824c8909a7e2ad81cc2fc0526d3a478e9fe/proposals/stdlib/KEEP-0190-durations-and-time-measurement.md?plain=1#L139) from unrelated sources.
- **Our own mistake.** [chute.ends](../tests/park/rules/chute_ends.py) doubles a height above the datum for a wet slide. A slide that passes on low ground gives 200,200 mm when the park lies 100 m higher (ran with `lox check`). [chute.run](../tests/park/rules/chute_run.py), the first example of [plain checks](plain-checks.md), compares a height above the datum with the "height of the platform".
- **Against it.** Au says ["most use cases don't need it"](https://github.com/aurora-opensource/au/blob/6190171e79604688b7b4739fdea3d8e9eed0162b/docs/discussion/concepts/quantity_point.md?plain=1#L163-L164), and mp-units sees points [misused for amounts](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/blog/posts/introducing-absolute-quantities.md?plain=1#L53-L55). So take two concrete types, never a general point with origins. A map has [one datum](../schema/src/layout.rs) anyway.
- **Compiler.** A trial took [24 lines](../bench/quantity_patterns/height.diff). 33 of 35 park rules kept every byte. It refused exactly the two rules above.
- **Cost.** `height_at` changes its type, which breaks a [stable word](rule-stability.md) for some rules. Do it with 0.2.0, or under a new name. A limit on a height above the datum needs `.above_datum()`.
- **Languages.** All. **Fit.** Contradicts "distances" as one type.

### 2. A bearing is a place on a circle

```python
off = abs(line_direction_deg(chute, end) - 0.0)          # today, 359.0 for one degree west of north
off = abs(NORTH.turn_to(line_direction(chute, end)))     # with it, 1°
```

A bearing plus an angle is a bearing. `a.turn_to(b)` is the shorter turn in (−180°, 180°]. A bearing has no `<`, no `-` and no `* 2`.

- **Evidence.** Astropy has `Longitude` beside `Angle`, and still 10° − 350° gives −340° (ran), so the turn needs its own word. euclid has it as [`angle_to`](https://github.com/servo/euclid/blob/60f2bd96deec0c0683eeddd737e0dc070a25e9af/src/angle.rs#L132). A Turf user wrapped by hand and [a westbound line pointed east](https://github.com/Turfjs/turf/pull/3237).
- **The edge.** euclid's `positive()` [can return the full circle](https://github.com/servo/euclid/issues/555). `Angle.bearing()` on `next/units` already guards against that. Keep the guard.
- **Compiler.** As for heights, and direction words that return a `Bearing`. **Cost.** A second type, and new names beside `direction_deg`.
- **Languages.** All. **Fit.** Moves `bearing()` and `turn_to` of `next/units` from `Angle` to `Bearing`.

### 3. A reading is born with its unit

```python
steep = heights(chute).max_rate()              # today a float, like share_below(...)
check(heights(chute).steepest() <= max_grade_mm_per_m)   # with it a Slope
```

- **Evidence.** Turf returns a bare number, takes the unit as an option and falls back to kilometres when the option is misspelt (ran, 7.5.1). Go's maintainers call bare nanoseconds in JSON ["a clear mistake"](https://github.com/golang/go/issues/71631). mp-units 2.5 accepted ["a slope read as an angle"](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/blog/posts/2.6.0-released.md?plain=1#L326), and Pint's maintainers explain that [they differ](https://github.com/hgrecco/pint/issues/1453).
- **Today** a slope and a share are both `float`, so swapping them passes every check. With `Slope` both checkers refuse it ([probe](../bench/quantity_patterns/wrong.py)).
- **Which words.** `max_rate`, `rate_at`, `direction_deg`, `line_direction_deg`, `vertex_turn_deg`, `turn_deg`, `angle_between` (its arguments) and `square_meters`.
- **Compiler.** A constant factor and a type per word. **Cost.** One new name each, the old ones stay.
- **Languages.** All. **Fit.** Extends the picks.

### 4. A value prints in a unit that somebody wrote

`m(1234.5678)` prints `48605 in` and `mm(0)` prints `0 km`, on `main` and on `next/units` (ran). The shortest text wins, and `:g` drops digits.

```python
print(m(1234.5678))            # today 48605 in, with it 1234.5678 m
```

- **Evidence.** Swift's formatter [changes to miles](https://github.com/swiftlang/swift-corelibs-foundation/blob/a8b50edda6d730571f491f5889bace2c6d4fece4/Sources/Foundation/MeasurementFormatter.swift#L40) unless told not to.
- **Do.** Print metric units only, all digits, and zero in the base unit of the kind. Print `in` or `ft` only if asked. In a finding use the unit of the limit.
- **Compiler.** Nothing. **Cost.** Expected texts in tests. **Languages.** All. **Fit.** No pick touches it.

### 5. Every kind divides by itself

```python
share = pit.size().part_of(lawn.size())        # today, 0.0 for an empty lawn
share = pit.size() / lawn.size()               # with it, a gap for an empty lawn
fall = grade.over(run)                         # the way back from slope(fall, run)
```

- **Evidence.** Kotlin and Python divide [durations](https://github.com/JetBrains/kotlin/blob/c923a1cf14b0f1b3997a5b88ad282e00548a7b86/libraries/stdlib/src/kotlin/time/Duration.kt#L507) by durations. Swift offers no ratio and no area.
- **Today** only lengths can on `next/units`. Areas, angles, durations and schema kinds are refused (ran).
- **Compiler.** The quotient that lengths need, for all kinds. **Cost.** Two divisions with different answers for zero, so say in the docs that `part_of` hides an empty whole.
- **Languages.** Operators in Python and Rust, a method in TypeScript. **Fit.** Widens "length / length".

### 6. A wrong use names both kinds and the way out

On `next/units`, `width / 2 * m` in Python stops with "int() argument must be a string, a bytes-like object or a real number, not 'Length'" (ran). The compiler already says "a quantity needs a number, and this is Length".

```python
half = width / 2 * m    # with it: "width / 2 is already a Length. Leave out `* m`"
```

- **Evidence.** The author of dimensioned calls messages its ["biggest weakness"](https://github.com/paholg/dimensioned/blob/615c908ae5735435077a73e74d0e996c49d46015/README.md?plain=1#L102). Pint reads `3 l / 100 km` as a volume times a length, because units bind [like numbers](https://github.com/hgrecco/pint/blob/bbbb2451b8ffc5d65f6a1ae90f5e2b7ca7aa2703/docs/user/defining-quantities.rst?plain=1#L130).
- **Do.** Let `Unit` refuse a quantity, a unit times a unit and `10 / length`, each with its own sentence. **Compiler.** A hint more for `10 / length`. **Cost.** Small.
- **Languages.** Python first. Rust and TypeScript already name both types. **Fit.** Supports the picks.

### 7. The unit at the exit is an object, not a text

```python
height.count("mn")      # today both checkers accept the slip
height.count(mm)        # with it they refuse seconds and any slip
```

- **Evidence.** Au on chrono: a bare count ["gives the reader no idea"](https://github.com/aurora-opensource/au/blob/6190171e79604688b7b4739fdea3d8e9eed0162b/docs/tutorial/101-quantity-makers.md?plain=1#L153-L154) what it means. The same holds for rounding: Au calls an integer height ["ill-formed"](https://github.com/aurora-opensource/au/blob/6190171e79604688b7b4739fdea3d8e9eed0162b/docs/reference/math.md?plain=1#L479) without a unit. Python's docs warn of a ["somewhat common bug"](https://github.com/python/cpython/blob/5a2479894de2426ffda278a1b81424cbc90ab5c2/Doc/library/datetime.rst?plain=1#L318) with `.seconds`, which is only a part.
- **Do.** Keep the text for old rules, show only the object, and let `lox upgrade` rewrite. Never add `float(length)`, `.value` or a part such as `.minutes`.
- **Compiler.** Done on `next/units`, and it refuses the slip in the text too. **Cost.** None at run time. **Languages.** Python, then Rust, whose text panics on a slip. TypeScript checks its text already. **Fit.** This is the pick.

### 8. Zero has a kind and is never false

```python
total = sum(gaps, Length.zero())     # today mm(0), any unit will do
if depth is None:                    # never `if not depth`
```

- **Evidence.** Python made midnight false and [took it back](https://github.com/python/cpython/blob/5a2479894de2426ffda278a1b81424cbc90ab5c2/Doc/library/datetime.rst?plain=1#L1923). Astropy [now raises](https://github.com/astropy/astropy/blob/424b0093652dc2f028cf1b7fa17e96b7430e1181/CHANGES.rst?plain=1#L4527), as we do.
- **The other school.** Pint made [zero a special case](https://github.com/hgrecco/pint/blob/bbbb2451b8ffc5d65f6a1ae90f5e2b7ca7aa2703/CHANGES?plain=1#L1135) for `sum`, Astropy since ["0 can have any unit"](https://github.com/astropy/astropy/pull/1254). mp-units and Au chose a named zero, since a literal [stops being one](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/getting_started/faq.md?plain=1#L124) inside a function. An empty `sum(gaps)` would still be the integer 0.
- **Not for places.** Au [forbids it](https://github.com/aurora-opensource/au/blob/6190171e79604688b7b4739fdea3d8e9eed0162b/docs/discussion/concepts/zero.md?plain=1#L126), so `Height` and `Bearing` have no `zero()`.
- **Compiler.** `zero()` as a constant. **Languages.** All. **Fit.** This is the pick.

### 9. `==` takes only its own kind

```python
if chute.length() == deg(5):    # today strict mypy and Pyright accept it
```

- **Evidence.** The same slip passes with `timedelta == 5` (ran). encomp, a typed library on Pint, declares `==` per kind, and both checkers then refuse it (ran).
- **Do.** Give `Quantity.__eq__` the type `Self` with one ignored override. Both sides must be narrow, as the [probe](../bench/quantity_patterns/wrong.py) shows. `length == 5` still passes, since `int` accepts anything.
- **Compiler.** Nothing, it [refuses all of these](../compiler/src/check/values.rs). **Cost.** One comment. **Languages.** Python. **Fit.** No pick touches it.

### 10. The base unit is a whole number

```python
m(0.1) + m(0.2) == m(0.3)    # true with us, false in Pint and js-quantities (ran)
```

- **Evidence.** Pint users [expected true](https://github.com/hgrecco/pint/issues/1837). In Pint, `3 * ft == 1 * yd` holds and their hashes differ (ran). Kotlin and Go store whole numbers.
- **Do.** Keep it, and say it on the first page about units. After a division compare with `<=`, not with `==`. No tolerance hidden in `==`.
- **Compiler.** Nothing. **Languages.** All already. **Fit.** No pick touches it.

## What do the checkers really catch?

Strict mypy 2.5.0 and Pyright 1.1.414 agree on every line tried. One class per kind is enough for `+`, `<`, limits and arguments.
Both miss `max(length, angle)`, `sorted([length, angle])`, `sum(lengths, angle)` and `if length:`. The compiler refuses the lot (ran), but interpreted examples may never reach the line. Tell people that `lox try` is the check, not mypy.
A generic such as Pint's `Quantity[float]` types only the number, so metres plus seconds pass Pyright (ran). encomp pays for full dimensions with 544 overloads in one file and 4.8 s for a cold mypy, against 0.5 s for `timedelta` (ran).
A point must not inherit from a difference. `datetime` inherits from `date`, a [mistake in a typeshed maintainer's view](https://github.com/python/typeshed/issues/4802), so checkers accept a comparison that raises.

## What the libraries took back

| Library | Took back |
| --- | --- |
| mp-units | [Literal suffixes](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/blog/posts/2.0.0-released.md?plain=1#L108), required parentheses, slope to angle |
| uom | [Numbers as angles](https://github.com/iliekturtles/uom/issues/188), and the [product of a list](https://github.com/iliekturtles/uom/blob/a465bcc2b3bf67f9f12fc0b133d371762d9d8fe4/CHANGELOG.md?plain=1#L717) |
| Kotlin | `inSeconds` for [`inWholeSeconds`](https://github.com/JetBrains/kotlin/blob/v1.5.0/libraries/stdlib/src/kotlin/time/Duration.kt), a float inside |
| Astropy | Zero as false, and a [bare number as days](https://github.com/astropy/astropy/blob/424b0093652dc2f028cf1b7fa17e96b7430e1181/CHANGES.rst?plain=1#L5588) |
| Go | Nothing. [A safer Duration](https://github.com/golang/go/issues/20757) is open since 2017, and a check for a product was [closed](https://github.com/golang/go/issues/64420), as the product is valid and widely used. So refuse on day one |

## What to leave out

| Leave out | Why |
| --- | --- |
| General points with origins, `delta` and `absolute` | Newcomers [do not know them](https://github.com/mpusz/mp-units/blob/fa4fc81c0435a80a612b2addcf1734b052262440/docs/blog/posts/2.3.0-released.md?plain=1#L137-L138). Two named types do the work |
| Dimensions in the type, `Length[mm]`, units as `m / s` | Overloads and long messages, for a handful of kinds |
| A registry, units as text such as `"5 m"` | Read at run time, so no checker sees them. quantiphy [ignores units in sums](https://github.com/KenKundert/quantiphy/blob/5166a3081f3e2463ce6f1d56eeda012da0fd0d81/doc/user.rst?plain=1#L688) |
| Radians in public, angles as numbers | Pint [cannot tell an angle](https://github.com/hgrecco/pint/blob/bbbb2451b8ffc5d65f6a1ae90f5e2b7ca7aa2703/docs/user/angular_frequency.rst?plain=1#L24) from a number |
| Percent that turns into a number by itself | ["Stray factors of 100"](https://github.com/aurora-opensource/au/blob/6190171e79604688b7b4739fdea3d8e9eed0162b/docs/discussion/concepts/dimensionless.md?plain=1#L86-L87) |
| Units chosen by locale or size | See pattern 4 |
| Our own messages in mypy through `@deprecated` | Without an extra flag strict mypy then accepts the mistake (ran) |
| No units, but good docs | Shapely calls its distance ["unitless"](https://github.com/shapely/shapely/blob/d2ae6305a5e88adfe0815aa4d212a488e7266dd9/src/shapely/geometry/base.py#L347), and [a user asks](https://github.com/geopandas/geopandas/discussions/2797) what a distance means |

**Not found.** No library has a slope type. None of the authors wrote about `min`, `max` or empty sums at length. Kotlin and Swift were read, not run. unxt, unyt and F# gave nothing that changes the order above.
