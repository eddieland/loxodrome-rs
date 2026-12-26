# Numerical and verdict checks

I tested commit `5a86cb2db51814e9b8e366da9983015d57dd620a` in a separate export. The most consequential result was a finding that disappeared when I cut the map at the documented margin. I also found two accepted Python programs that changed verdict when compiled. The four existing rules I compared agreed across languages, including on one incorrect area.

These are ranked by the effect on a map user, with unusual inputs ranked lower. Confidence covers the expected answer. All observed answers are in [results.txt](results.txt), grouped by script. The examples are reduced cases I ran, with no claim of global minimality.

Map positions below are `[latitude, longitude]` in nanodegrees. Let `O=[0,0]`, `E=[0,100000]`, `N=[100000,0]`, `W=[0,-100000]`, `S=[-100000,0]` and `Q=[100000,100000]`. Areas close automatically. The one-row rule tests use rail `R=[O,[0,1]]`. Surface-library inputs use degrees.

## 1. A permitted map cut changes a finding into a pass

**High confidence** · [pieces.py](pieces.py) · `contract.md:39`

Zone A has outline `[O,E,Q,N,O,[100000,50000],[50000,100000]]`. It links to solid yard B, `[O,E,Q,N]`. The only post P is at `[50000,50000]`. Judge A with 1 m reach and allow zero posts within 1 m of B.

- Full map → finding of 1. Keep B and supply an empty post table → pass. Plain and compiled Python agreed.
- Both should give **`beyond_reach` about B**. P is inside B and in A’s triangular cutout. The engine confirmed both membership tests. Independently, perpendicular distances from P to the three cutout sides are 2.486, 3.922 and 2.476 m. A piece covering A plus 1.001 m can omit P. Searching all of B already exceeds the allowance.

`engine/src/session/geometry.rs:43–57,187–192` checks coverage through `engine/src/nearby.rs:180–189`. The latter infers full coverage from the border when no vertex of A lies strictly inside B. Here every cutout vertex lies on B’s border. Moving the two side contacts inward from 100000 to 95000 produced the expected gap on both maps.

## 2. A nearly antipodal line is sampled in the wrong hemisphere

**High confidence** · [earth.py](earth.py) · `docs/wiki/Distances.md:41–43` and the spacing bound in `loxodrome-rs/src/polyline.rs:15–23`

`LineString([(0,0),(0,179.999999)]).densify(None,61,10)` inserted longitudes **−89.99999939° and −90.00000183°**. The largest gap was 89.99999939°, exceeding the 61° maximum. The shorter equatorial arc is uniquely eastward. Equal thirds give **+59.99999967° and +119.99999933°**. The 170° control worked.

The spherical distance came out 20,015,114.442035925 m, the exact-antipode result. Using unit vectors and 65-digit arithmetic, `2 R atan2(‖u−v‖, ‖u+v‖)` with R = 6,371,008.8 m gives 20,015,114.330840844 m. The 0.111195 m error matters because interpolation divides by the sine of an angle rounded to nearly π. See `loxodrome-rs/src/algorithms/spherical.rs:83–90`, `loxodrome-rs/src/distance.rs:310–314` and `loxodrome-rs/src/polyline.rs:329–350,367–375`.

## 3. A zero-length line loses an exact contact

**High confidence** · [maps.py](maps.py) · `schema/src/engine.toml:54–58` explicitly says lines sharing a position touch there. See also `docs/wiki/Engine.md:20`.

A = `[O,O]` with heights 100 and 200 mm, B = `[O,E]`. Both argument orders and both row orders returned **zero contacts**. The shared set is exactly **one point, O**. With A = `[O,O,N]` or `[O,N]` the count was one. Nearest-point lookup on A correctly gave the first height.

`engine/src/geometry.rs:130–139` calls `engine/src/meet.rs:24–30,98–102`. Filtering zero-length edges leaves no candidate for A.

## 4. Two touching triangles can have zero reported area

**High confidence in the discrepancy, medium in the intended fill convention** · [maps.py](maps.py), [compare.py](compare.py) · `loxodrome/src/loxodrome/rules/schema.py:327–333`, `docs/wiki/Engine.md:17–25`, `tests/park/rules/pit_size.py:10–15` and `pit_size.toml:2`

The accepted pit `[O,E,N,O,S,W]` measured **0 m²**. Plain Python and the Python, Rust and TypeScript modules all reported 0 dm² against a 400 dm² minimum. Reverse just the second triangle to `[O,E,N,O,W,S]` and the pit measures **123.090724567172 m²** and passes.

Both outlines contain `[25000,25000]`, `[-25000,-25000]` and O. The triangles share only O. Projecting WGS84 coordinates onto the tangent plane at O and rounding to micrometres gives two half-products of 11.131949 m and 11.057428 m. Their combined footprint rounds to 12,309 dm². The docs describe size seen from above but leave self-touching outlines underspecified. `engine/src/measure.rs:164–178,181–192` uses parity for containment and takes the absolute value only after summing signed areas, so the lobes cancel.

## 5. Accepted Python changes verdict when the name `_` is read

**High confidence** · [rebind.py](rebind.py) · `docs/wiki/Python-Compiler.md:9` promises “It gives what Python gives, or it stops.”

Both sources passed strict mypy, Ruff, compilation and their examples. Neither execution stopped. Each needs only R.

| Accepted code | Input and maximum | Plain Python and hand check | Compiled module |
|---|---|---|---|
| Helper parameter `_: int`, then `_, _ = _ // 2 * 2, _` and `return _` | 1, max 0 | RHS is (0,1). The last assignment wins. Finding 1 | **Pass**. At input 3 it reported 2 instead of 3 |
| Global `_ = 2`, then `sum(_ for _ in range(rail.counted))` | 2, max 2 | Local indices sum to 0 + 1 = 1. Pass | **Finding 4**, consistent with adding the global twice |

`compiler/src/check.rs:421–428,1065–1066` exempts `_` from the duplicate-target check and unpacks in reverse. At lines 1143–1148 a new `_` binding is discarded. The generator sets up its own scope and unpacks at `compiler/src/check/loops.rs:398–414`.

## 6. A certain finding becomes an unknown result

**High confidence** · [limits.py](limits.py) · `README.md:41`, `docs/wiki/Rules.md:17`, `contract.md:164`

R has count 1 and a required choice of `a` or `b`. The default maximum is 2. Both choices override it to 0. Explicit `a` and explicit `b` each returned a finding of 1. Omitting the choice returned **`missing_value` for group** in plain and compiled Python. Exhausting the allowed choices proves **finding 1** is certain.

`engine/src/judge.rs:873–884` retains the default among the candidates even when the exceptions cover the entire domain. Lines 815–823 then treat the verdict as uncertain.

## 7. A link reports a warning when an error is possible

**High confidence** · [limits.py](limits.py) · `contract.md:37,164` requires the highest possible severity for a certain finding.

R has count 1, group `a` and a link to post P at O. The default is maximum 2, warning. Group `a` has maximum 0, warning, and `b` has maximum 0, error. P allows `a`, `b` or `c`. I ran each completion and got **warning, error, warning** respectively. With P’s group omitted both hosts gave **warning**. The finding is certain because R always fails. The highest possible severity is **error**.

`engine/src/judge.rs:815–824,839–842` skips an uncertain end before considering its severity, then returns the certain end’s finding.

## 8. Equal points acquire bearings of up to 180°

**High confidence** · [earth.py](earth.py) · `docs/wiki/Distances.md:20` specifies zero bearing for equal points.

For WGS84 `(0,0) → (0,0)`, the scalar result was **(0 m, 0°, 0°)**. A batch of one gave **(0 m, 180°, 180°)**. The batch loop at `loxodrome-rs/src/python.rs:1299–1308` omits the scalar zero-distance handling in `loxodrome-rs/src/algorithms/geographiclib.rs:53–55`.

On the sphere, `(90,0) → (90,90)` gave 45° and 135°, and `(0,180) → (0,−180)` gave 90° and 90°. Each pair names one physical point. Residual distances of 0.55 and 1.56 nanometres bypass the exact-zero check in `loxodrome-rs/src/distance.rs:302–323`. The bearings are the significant error here.

## 9. A long retraced line loses its own endpoint

**High confidence, unusual input** · [maps.py](maps.py) · `schema/src/engine.toml:9`, `README.md:73` and the explicit invariant in `engine/src/geometry_tests.rs:65–67`

One accepted line, at most 19,926.181 m from its first point, has 983 positions.

```python
[O] + [[0, (-1)**i * 179000000] for i in range(422)] + [[0, 46*(i%2)] for i in range(560)]
```

`line_length` and `length_before` at the final position both gave 16,817,678,944,700.248 µm. Feeding that same length to `place_along` gave **−2 (None)**. It should return the drawn end **[0,46]**. Dropping the last position restored the correct endpoint. My 60-digit sum of WGS84 chords was 16,817,678,944,699.298743 µm. `engine/src/measure.rs:196–199` sums edges and `engine/src/geometry.rs:17–19,31–47` subtracts them one at a time with a fixed 1 µm tolerance.

## 10. Changing units at a half-micrometre changes a verdict

**Medium confidence, least certain** · [units.py](units.py) · `docs/wiki/Schema.md:18` and `loxodrome/src/loxodrome/rules/quantities.py:24–26,144–145`

R has count 1. Measure `round(rail.width.count("um")) - 500`, maximum 0. **500.5 µm gave a finding of 1. Both 0.5005 mm and 0.0005005 m passed** in both hosts. Decimal multiplication gives 500.5 µm in all three cases. Rounding halves away from zero gives 501 µm, hence a finding of 1 for each.

`engine/src/rows.rs:227–228,267–270` converts to binary floating point before scaling. For instance, `0.5005 * 1000` becomes 500.49999999999994. The verdict difference is reproducible. Whether it violates the contract is less clear because the docs do not specify exact decimal conversion before rounding.

## What I would change and in what order

All ten cases reproduce independently on the tested commit. **No fix is a prerequisite for another.** I would coordinate two pairs of fixes. I would settle the meaning of a filled area for 1 and 4 together, then use that definition for both. I would work on 6 before 7 because the engine determines which limits are possible before it decides severity.

| Finding | Change | Reason and relationship to other findings |
| --- | --- | --- |
| 1. Map cut | Code | Check coverage of the entire linked footprint, including cutouts. Return `beyond_reach` when coverage cannot be established. Use the fill convention from 4. Changing the area sum alone leaves this coverage test unchanged. |
| 2. Near antipodes | Code | Preserve the small difference from 180° and use stable interpolation on the shorter arc. Check the spacing of the emitted points. Shares spherical distance arithmetic with 8, but neither fix requires the other. |
| 3. Zero-length contact | Code | Treat a fully collapsed line as one point for contact tests and report the shared position once. Independent of 9, which concerns distance along a line. |
| 4. Touching triangles | Code and docs | Specify the same even–odd interior for size that membership already uses. Measure that footprint regardless of winding. This also defines the cutout in 1. |
| 5. Python bindings | Compiler code | Preserve Python assignment order and generator scope for a readable `_`, or reject constructs the compiler cannot preserve. The two examples exercise separate binding paths. Neither relies on another finding. |
| 6. Unknown choice | Code | Include the default only when a legal completion can select it. This determines the candidate limits consumed by 7. The single-row case here needs no severity change. |
| 7. Link severity | Code | Once a finding is certain, consider the highest severity of any possible broken limit at either end. In this case group `c` really can select the default, so fixing 6 alone leaves the warning. |
| 8. Equal-point bearings | Code | Recognize equivalent coordinates at a pole and at ±180°, and apply the scalar zero-bearing rule to batches. Preserve genuinely short nonzero lines. The batch case is independent of the spherical calculation in 2. |
| 9. Lost endpoint | Code | Make endpoint lookup consistent with the engine’s own accumulated length. Keep the existing check for a point beyond the end. Independent of 3 and of input conversion in 10. |
| 10. Unit conversion | Docs first, then code | Specify that equivalent decimal inputs scale to base units before a single half-away-from-zero rounding. I recommend implementing that policy so changing units cannot flip this verdict. This is a contract choice, independent of the other nine. |

## Checks that held

- [compare.py](compare.py) compared complete reports for `swing.room`, `pit.size`, `net.tested` and `post.near` in plain Python and the three compiled languages under the native host. All matched in both row orders. Equivalent gram and kilogram inputs agreed. 199,499 g reported 199 kg and 199,500 g passed the 200 kg limit.
- [compiler.py](compiler.py) found matching reports for 11 other accepted programs on ten rows each, covering signed division and remainder, half ties, missing values, lazy and eager evaluation, slicing, zip, key functions, loops, list aliasing and line length.
- The independent arc and chord checks agreed within 1 µm for the one-degree controls, the polar and date-line crossings tested, the exact antipodal distance including WGS84 meridian integration, the one-nanodegree line and the 33.4 km chord. Duplicate samples collapsed. Hausdorff ties selected the first candidate and clipping preserved indices. Nearby posts stayed in distance then ID order under reversal.

## Scope and reproduction

I did not test the browser host, incremental edits, profiles, every rule, or every accepted language construct. I excluded the documented surface-tree date-line fault at `docs/wiki/Distances.md:32–37`. Comparing reports cannot independently validate shared engine arithmetic, which is why the geometry checks use separate calculations.

From this folder on x86-64 Linux, with Python 3.12, uv, Node/npm, Make, Git, curl and native build tools, run the following. Setup needs network access for dependencies and creates a disposable `work/` here. The tests print observed differences and assert the controls. A successful exit means the comparisons ran.

```sh
bash setup.sh /workspace/loxodrome-rs
bash run.sh
```

The repository path can be replaced by a checkout containing the tested commit. [probes.py](probes.py) creates the small schemas and rules in the export, invokes `lox-compile` and runs `lox-judge`. [languages.sh](languages.sh) uses the repository’s Rust and TypeScript build recipes.

**For a repair session**, [setup.sh](setup.sh) pins the original commit and reuses an existing `work/src`. To compare a proposed fix, use a fresh copy of this test folder outside the checkout. Put the proposed source tree in that copy’s `work/src` before running setup, then compare the new output with [results.txt](results.txt). Edits in the main checkout alone will not affect the exported build.
