# Windows and traces

**Accepted and being built.** All three words extend [a value all along a line](geometry.md#a-value-all-along-a-line).
The examples marked "after" need the new words. Those marked "before" work today.

Steps 1–3 are in place. For a chute, start with the [park rule and the recipe for shorter drops](geometry.md#how-far-does-a-chute-fall-over-exactly-5-m).

Two questions led to this design.

1. **How steep is any 5 m of a chute?** `rate_at` and `max_rate` look at one
   edge. Two survey points 10 cm apart, one of them 2 cm too high, turn a 20 %
   chute into 40 %.
2. **How much does a walk tilt between its kerbs?** That is one profile
   divided by another. So is a slide between its rims.

## Recommendation

Build three engine words, in this order. Then stop until a rule asks for more.

| Word | For a rule author | Why |
| --- | --- | --- |
| `along_change` | `line.change_over(m(5))`, a new profile | Every window of one length. Used twice, it finds a spike |
| `along_stretches` | `width.stretches_below(mm(900))`, a list of profiles | Where something holds, for how long, and where two things hold together |
| `along_ratio` | `rise.max_over(width)`, two readings | The worst tilt, also between drawn places |

Leave these out.

- **A word for the greatest fall within a window.** Eight lines with today's
  words are exact. [See below](#the-greatest-rise-or-fall-within-a-window).
- **A word for a spike.** It is `change_over` twice.
- **Sum and difference of two profiles.** `height_above` is already the
  difference people ask for. [The design is here](#sum-and-difference) for the day a rule needs it.
- **A profile of ratios.** It would need a second kind of profile and reading in
  three languages, only because its values are not lengths.

**Every profile stays a length along the first side.** That one decision keeps
`min`, `max`, `mean`, `share_below`, `trim` and the rest working on the new
profiles without a change, and no new unit appears.

## Is there something simpler?

For the window, nearly. An exact loop needs no new word, and for a line of 256
edges it took 0.26 ms natively. Speed alone does not justify a word. These do.

- **The loop that people write first is wrong.** It goes from each drawn place
  to the first drawn place at least 5 m on. On the timing map below it finds a
  fall of 1,250 mm where the greatest fall over 5 m rounds to 1,149 mm. That is 9 % too much.
  Stopping at the last drawn place within 5 m gives just 1,054 mm and
  passes a limit of 1,100 mm.
- **The exact loop has to start at each bend and also 5 m before each bend.**
  Without the second half it misses windows that end at a bend.
- Among equal windows the loop points at the one it meets first, which need not
  be the first on the chute.

For the tilt, a loop over `width.readings()` is close. It misses a worst place
that lies between two readings. Of 200,000 random stretches between rims 40 to
80 cm apart, the worst case read 10.9 % where the tilt was 12.0 %. So
`along_ratio` comes last.

For "both at once" a loop has no good answer. It would have to work out where
each profile crosses its limit.

Two simpler ideas do not work.

- **Skip edges shorter than 1 m.** This also skips a real ledge, and the
  answer depends on how densely somebody drew the line.
- **Smooth the survey first.** Then a finding points at a height that nobody
  measured.

## What a loop costs today

Each number is microseconds for one judgement with one line on each side.
The maps have surveyed heights, drawn places about 0.67 m apart and a fall of
about 20 %. The loops are those of this page, returning a `Measured` and with
limits that suit the map. Run `make bench-along` and read the `survey`
rows with one line per bank. The [driver](../bench/along/run.mjs) compares
every page report with the native report. Times are medians of 11 runs after
three warmups on each host. Steps count one judgement.

| Question, by hand | 16 edges, native / page | 256 edges | 4,096 edges | Steps at 4,096 |
| --- | ---: | ---: | ---: | ---: |
| Fall over 5 m, drawn places only (wrong) | 26 / 15 | 76 / 59 | 777 / 931 | 145,762,160 |
| Fall over 5 m, exact | 34 / 30 | 258 / 215 | 4,946 / 3,790 | 391,675,136 |
| Fall within 5 m, exact | 34 / 48 | 414 / 479 | 7,836 / 6,982 | 689,558,803 |
| Fall within 100 m, exact | 21 / 18 | 1,182 / 1,267 | 32,590 / 30,910 | 859,653,361 |
| Spike against 200 mm on each side (drawn centres only) | 27 / 20 | 193 / 109 | 2,752 / 2,684 | 227,212,607 |
| Tilt at the readings (can miss) | 36 / 25 | 330 / 247 | 4,159 / 4,433 | 291,311,847 |
| Steep and narrow, sampled (can miss) | 33 / 23 | 262 / 207 | 6,547 / 4,958 | 417,607,540 |

`bump_drawn` tries drawn centres only. A worst centre can also lie 200 mm
either side of a bend. `both_sample` asks a slightly different question.
It tests the local slope at a midpoint. The proposed rule tests the fall
over the next meter.

Two rules with today's words give an estimate of the cost of the new words.

| Stands in for | Rule | 16 edges, native / page | 256 edges | 4,096 edges | Steps at 4,096 |
| --- | --- | ---: | ---: | ---: | ---: |
| `change_over(w).min()` | `height_above(a, b).max()`, which merges two sets of bends | 9 / 20 | 43 / 77 | 795 / 1,345 | 2,449,935 |
| Opening both profiles of a tilt | `height_above(a, b).max()` and `paired_gap(a, b).min()` | 33 / 29 | 193 / 212 | 2,921 / 2,924 | 4,894,777 |

- **Time.** On 4,096 edges the merge took about a sixth of the time of the
  exact window loop natively and a third on a page. Opening both profiles
  took about two thirds of the time of the tilt loop on either host.
- **Steps.** The merge took about one step for every 160 of the exact loop. Each word costs 5,000 steps, and the exact
  window takes 19 words for each edge. A rule has [`STEPS`](../host/src/lib.rs) for a
  map and `STEPS_EACH` more for each thing. With the exact loop a line of about 1,000
  edges spends its own `STEPS_EACH`. Eighteen lines of 4,096 edges stop the rule.

## One: a sliding window

### The mean slope over every window

`line.change_over(w)` is a new profile. At each place its value is the height
`w` further on, less the height here. Falling is negative. Divide by `w` for
the mean slope.

**Before**, the measuring lines of a rule in Python:

```python
line = heights(chute)
last = line.length() - m(5)
worst, top = line.at(mm(0)).value - line.at(m(5)).value, mm(0)
for bend in line.readings():
    for start in (bend.after, bend.after - m(5)):
        if mm(0) <= start <= last:
            fall = line.at(start).value - line.at(start + m(5)).value
            if fall > worst:
                worst, top = fall, start
return check(max(mm(0), worst) <= max_fall_mm, at=line.at(top).at)
```

In TypeScript:

```typescript
const line = heights(chute);
const last = line.length().minus(meters(5));
let worst = line.at(mm(0)).value.minus(line.at(meters(5)).value);
let top = mm(0);
for (const bend of line.readings()) {
  for (const start of [bend.after, bend.after.minus(meters(5))]) {
    if (start < mm(0) || start > last) continue;
    const fall = line.at(start).value.minus(line.at(start.plus(meters(5))).value);
    if (fall > worst) [worst, top] = [fall, start];
  }
}
return { value: worst.max(mm(0)), at: line.at(top).at };
```

In Rust:

```rust
let line = heights(chute)?;
let last = line.length() - meters(5.);
let fall = |start: Length| -> Known<Length> { Ok(line.at(start)?.value - line.at(start + meters(5.))?.value) };
let (mut worst, mut top) = (fall(mm(0.))?, mm(0.));
for bend in line.readings()? {
  for start in [bend.after, bend.after - meters(5.)] {
    if start >= mm(0.) && start <= last && fall(start)? > worst {
      (worst, top) = (fall(start)?, start);
    }
  }
}
Ok(measured(worst.max(mm(0.))).at(line.at(top)?.at))
```

**After:**

```python
fall = heights(chute).change_over(m(5)).min()
return check(max(mm(0), mm(0) - fall.value) <= max_fall_mm, at=fall.at)
```

```typescript
const fall = heights(chute).changeOver(meters(5)).min();
return { value: mm(0).minus(fall.value).max(mm(0)), at: fall.at };
```

```rust
let fall = heights(chute)?.change_over(meters(5.))?.min()?;
Ok(measured((mm(0.) - fall.value).max(mm(0.))).at(fall.at))
```

Turn the sign of the least change and clamp the fall at zero. If every window
climbs, there is no fall. For the greatest climb take the greater of zero and
the largest change. For a grade limit divide the fall by the effective window
length with `slope`.

**What comes out.** `value` is a length. `at` is the start of the window and
`beside` its end, both on the first side. `after` is the start of the window,
counted from the original start of the walk as always.

**What a wrong height can do.** One height that is wrong by *e* changes no window
by more than *e*, so it changes the slope by at most *e*/*w*. If all heights can
be wrong by *e*, it is 2*e*/*w*. That is how to choose `w`. This chute is 10 m
long and falls 20 %, with a drawn place at each meter and at 4.9 and 5.1 m. The
2 cm spike is at 5 m.

| | Steepest edge | Over 0.5 m | Over 1 m | Over 5 m |
| --- | ---: | ---: | ---: | ---: |
| As built | 20 % | 20 % | 20 % | 20 % |
| With the spike | 40 % | 24 % | 22 % | 20.4 % |
| With a real step of 10 cm | 120 % | 40 % | 30 % | 22 % |

**A window also hides a real step.** The last row is a ledge, and over 5 m it
looks harmless. A slope rule needs a second rule beside it, for spikes or for
the greatest fall within a short window.

**At the ends.** A window lies inside the stretch as a whole. On a chute of 12 m
the windows of 5 m start at 0 to 7 m. No window runs past the end.

- A request up to 1 µm longer than the stretch uses the stretch length
  throughout. On one 5 m edge falling 1 m, asking for 5,000,001 µm gives
  −1,000,000 µm by interpolation or by slope times length. The two places
  are the ends of the edge.
- A window as long as the stretch gives one window. Its profile has length
  zero and still answers `min`, `max`, `at` and `mean`.
- More than 1 µm short gives `too_short`. To judge a shorter chute in full,
  write `line.change_over(min(m(5), line.length()))`.
- **Watch the grid in examples.** Map positions lie on a grid of about 0.1 mm.
  A chute drawn 5 m east at 51° north measures 4,999.97 mm, so a window of 5 m does not
  fit. Today `first(m(5))` gives no verdict on it for the same reason.
- `line.first(m(10)).change_over(m(5))` has the windows that lie in the first
  10 m. `line.change_over(m(5)).first(m(10))` has those that *start* there.

**Where a height is missing.** Only the two ends of each window count.
A summary needs the ends of every window it covers. A slice needs only
those in the slice. A second change applies the same test to each of its
two changes. With equal windows that needs three heights. A missing
observation needed to interpolate an end gives `missing_height` on its line.
Today's loop asks for all readings and needs a complete survey.

**Exact, and in linear time.** Between two neighbouring starts of interest both
ends of the window stay on their edges. The change is then affine, and an affine
value is least and greatest at the ends. The starts of interest are the bends
and the places `w` before a bend, at most twice as many as there are bends.
Merging the two sorted lists takes one pass. In 1,500 random lines no dense
sample beat these places.

**Ties.** On a chute of one straight edge all windows are equal. Worked out as
the difference of two interpolated heights they differ by about 5·10⁻¹⁰ µm, and
in a trial the pin jumped from the top to 15 m down. So while both ends lie on
one edge, take the value from the slope of that edge. All those windows then have
the same bits and the first one wins, as it does for `max` today. On a straight
chute with many drawn places the grid decides: windows differed by up to 14 µm.
An example should have one window that is clearly the steepest.

**Only for heights.** `change_over` takes `heights`, `height_above` and a change of
either. On a gap it would subtract two curves. That has no simple closed form, see
[the table](#which-extremes-have-a-closed-form). The Python and TypeScript
compiler rejects a known width at build time. If the field is known only
when the rule runs, a width stops the rule in all three languages.

### How far a height strays from its neighbourhood

Take the height at a place, less the straight line between the heights `a` before
and `a` after it. On an even slope that is zero, however steep.

*h(x) − (h(x − a) + h(x + a)) / 2*

This is minus half the change of the change. **So it needs no word of its own.**

**Before**, in Python:

```python
line = heights(chute)
last = line.length() - mm(200)
worst, top = mm(0), mm(0)
for bend in line.readings():
    s = bend.after
    if mm(200) <= s <= last:
        stray = bend.value - (line.at(s - mm(200)).value + line.at(s + mm(200)).value) / 2
        if stray > worst:
            worst, top = stray, s
return check(worst <= max_bump_mm, at=line.at(top).at)
```

In TypeScript:

```typescript
const line = heights(chute);
const last = line.length().minus(mm(200));
let [worst, top] = [mm(0), mm(0)];
for (const bend of line.readings()) {
  if (bend.after < mm(200) || bend.after > last) continue;
  const before = line.at(bend.after.minus(mm(200))).value;
  const next = line.at(bend.after.plus(mm(200))).value;
  const stray = bend.value.minus(before.plus(next).dividedBy(2));
  if (stray > worst) [worst, top] = [stray, bend.after];
}
return { value: worst, at: line.at(top).at };
```

In Rust:

```rust
let line = heights(chute)?;
let last = line.length() - mm(200.);
let (mut worst, mut top) = (mm(0.), mm(0.));
for bend in line.readings()? {
  if bend.after >= mm(200.) && bend.after <= last {
    let (before, next) = (line.at(bend.after - mm(200.))?, line.at(bend.after + mm(200.))?);
    let stray = bend.value - (before.value + next.value) / 2.;
    if stray > worst {
      (worst, top) = (stray, bend.after);
    }
  }
}
Ok(measured(worst).at(line.at(top)?.at))
```

**After:**

```python
bump = heights(chute).change_over(mm(200)).change_over(mm(200)).min()
return check(bump.value * -0.5 <= max_bump_mm, at=bump.beside)
```

```typescript
const bump = heights(chute).changeOver(mm(200)).changeOver(mm(200)).min();
return { value: bump.value.times(-0.5), at: bump.beside };
```

```rust
let bump = heights(chute)?.change_over(mm(200.))?.change_over(mm(200.))?.min()?;
Ok(measured(bump.value * -0.5).at(bump.beside))
```

`beside` is the end of the outer window, and that is the place in the middle.
`min` finds a bump, `max` a hollow.

**Choose `a` between two bounds.** The 2 cm spike from above, measured in three ways, in millimeters:

| 50 cm before and after | Spike of 20 mm | Slope changes from 10 to 20 % | Step of 100 mm | Even slope |
| --- | ---: | ---: | ---: | ---: |
| Against the straight line | 20 | 25 | 50 | 0 |
| Against the mean height | 18 | 12.5 | 45 | 0 |
| Against the median height | 0 | 0 | 0 | 0 |

- Take `a` at least as long as the edges beside the spike. Then the spike shows
  at full size.
- Where the slope changes by *g*, the line itself strays by *a·g*/2. So 10 points
  over 50 cm look like 25 mm, more than the spike. With `mm(200)` they look like
  10 mm. Stay below 2 × size / *g*.
- A single wrong height also gives half its size, with the other sign, `a` before
  and after it.

The mean bends the curve into parabolas, which needs a new kind of piece and
understates a spike. The median does not see this one at all. The chute falls 2 cm
over the same 10 cm, so the line never rises, and the median of a line that only
falls is the height in the middle.

**At the ends** nothing is said about the first and the last `a`. A spike there has
a neighbourhood on one side only, and looks the same as a change of slope. Ask
again with a shorter `a` on `first(…)` if the ends matter. Apply the 1 µm allowance to each change in turn.
With two full windows of length *a*, only the three heights count.

A spike is a fault of the survey more often than of the chute. Give it a rule
of its own, as a warning, and keep the slope rule free of it.

### The greatest rise or fall within a window

This asks for the worst fall between any two places at most `w` apart. A drop of
40 cm that climbs back by 20 cm within the same meter counts in full here. Over
exactly 1 m it is a change of only 20 cm.

Today's words answer it, exactly. Start at each bend and at `w` before each bend,
and take the lowest place of that slice.

**With today's words.** In Python:

```python
line = heights(chute)
worst, top = mm(0), mm(0)
for bend in line.readings():
    for start in (bend.after, bend.after - m(1)):
        if mm(0) <= start < line.length():
            low = line.between(start, min(start + m(1), line.length())).min()
            fall = line.at(start).value - low.value
            if fall > worst:
                worst, top = fall, start
return check(worst <= max_fall_mm, at=line.at(top).at)
```

In TypeScript:

```typescript
const line = heights(chute);
let [worst, top] = [mm(0), mm(0)];
for (const bend of line.readings()) {
  for (const start of [bend.after, bend.after.minus(meters(1))]) {
    if (start < mm(0) || start >= line.length()) continue;
    const low = line.between(start, start.plus(meters(1)).min(line.length())).min();
    const fall = line.at(start).value.minus(low.value);
    if (fall > worst) [worst, top] = [fall, start];
  }
}
return { value: worst, at: line.at(top).at };
```

In Rust:

```rust
let line = heights(chute)?;
let (mut worst, mut top) = (mm(0.), mm(0.));
for bend in line.readings()? {
  for start in [bend.after, bend.after - meters(1.)] {
    if start >= mm(0.) && start < line.length() {
      let low = line.between(start, (start + meters(1.)).min(line.length()))?.min()?;
      let fall = line.at(start)?.value - low.value;
      if fall > worst {
        (worst, top) = (fall, start);
      }
    }
  }
}
Ok(measured(worst).at(line.at(top)?.at))
```

- **Why this is exact.** Take the worst pair. If neither place is a bend, either
  one can move on its own until it is, or both are `w` apart and can move together
  until one is. The fall does not get smaller.
- **At the ends** the window is cut short, and that is right here. A fall within
  60 cm is also a fall within 1 m. A chute shorter than `w` has an answer.
- **A missing height** anywhere gives `missing_height`, because the lowest place
  could be there.
- **On a line that only falls** it equals the greatest fall over exactly `w`. Then
  use `change_over`.
- **The cost** grows with the edges in a window. With 5 m and with 100 m it took
  7.8 and 32.6 ms natively on 4,096 edges. If a real rule runs out of steps, build
  `along_within(profile, how, w)`. It returns one reading with the two places, in
  linear time, with a queue that holds the lowest bends of the current window.
  A trial of that in plain Python agreed with brute force on 400 random lines.

## Two: two traces combined

### When do two profiles fit together?

- **They follow the same first side:** the same lines in the same order. Then all
  bends have the same bits, and each place on the walk means the same in both. The
  second sides can differ, and one profile can have none.
- **Otherwise the rule stops** with a sentence that says so. Stretching one walk
  onto the other would give a number that means nothing. Two lines that belong
  together are what `height_above` and `paired_gap` are for. They pair equal
  fractions. Since it is the rule that is wrong and not the map, this is no gap.
  A line made by the rule that has grown in between counts as another walk.
- **They are read where both exist.** After `rise.trim(m(1))` only that part counts.
  A single shared offset gives the ratio there, subject to the width rules below. Disjoint profiles give `too_short`.
- **A missing height** needed on the common part gives `missing_height` for its own line.

### The ratio, for a tilt

`rise.max_over(width)` finds the place where a height divided by a gap is greatest,
and `min_over` where it is least. Both return two readings of that one place, from
`rise` and from `width`.

**Before**, in Python:

```python
rise = height_above(walk.left, walk.right)
width = paired_gap(walk.left, walk.right)
worst, at = pct(0), walk.left.start()
for spot in width.readings():
    tilt = abs(slope(rise.at(spot.after).value, spot.value))
    if tilt > worst:
        worst, at = tilt, spot.at
return check(worst <= max_tilt_pct, at=at)
```

In TypeScript:

```typescript
const rise = heightAbove(walk.left, walk.right);
let [worst, at] = [0, walk.left.start()];
for (const spot of pairedGap(walk.left, walk.right).readings()) {
  const tilt = Math.abs(rise.at(spot.after).value.partOf(spot.value));
  if (tilt > worst) [worst, at] = [tilt, spot.at];
}
return { value: Math.round(worst * 1000), at };
```

In Rust:

```rust
let (left, right) = (walk.left()?, walk.right()?);
let rise = height_above(left, right)?;
let (mut worst, mut at) = (0., left.start());
for spot in paired_gap(left, right)?.readings()? {
  let tilt = rise.at(spot.after)?.value.part_of(spot.value).abs();
  if tilt > worst {
    (worst, at) = (tilt, spot.at);
  }
}
Ok(measured(checked_round(worst * 1000., walk)?).at(at))
```

**After**, for the left kerb above the right one:

```python
rise, width = height_above(walk.left, walk.right).max_over(paired_gap(walk.left, walk.right))
return check(slope(rise.value, width.value) <= max_tilt_pct, at=rise.at)
```

```typescript
const [rise, width] = heightAbove(walk.left, walk.right).maxOver(pairedGap(walk.left, walk.right));
return { value: Math.round(rise.value.partOf(width.value) * 1000), at: rise.at };
```

```rust
let (rise, width) = height_above(left, right)?.max_over(paired_gap(left, right)?)?;
Ok(measured(checked_round(rise.value.part_of(width.value) * 1000., walk)?).at(rise.at))
```

For a tilt to either side compare the magnitudes of both extremes.

```python
rise = height_above(walk.left, walk.right)
width = paired_gap(walk.left, walk.right)
lo, width_lo = rise.min_over(width)
hi, width_hi = rise.max_over(width)
high = abs(slope(hi.value, width_hi.value))
low = abs(slope(lo.value, width_lo.value))
return check(max(low, high) <= max_tilt_pct, at=hi.at if high >= low else lo.at)
```

**Which units come out.** Two lengths. The author divides them with the words that
exist, `slope` in Python and `partOf` or `part_of` elsewhere. That is why there is
no profile of ratios and no new unit.

**When the width goes to zero.** At a pointed tip the sides meet at one
end of a piece. If the heights meet too, leave out the tip. For example,
width 1,000*t* µm and rise 100*t* µm give 10 % all the way to the tip at
*t* = 0. Keep the taper even where it is narrower than 1 µm. The limiting
tilt is constant on that piece, so take both readings at its other end,
including both places. No reading divides zero by zero.

A step at zero width gives `arithmetic`. So does a piece narrower than 1 µm
throughout. In particular, check that the other end of a tip's piece is
at least 1 µm wide before dividing. If the only shared offset
is a tip, leaving it out leaves no answer and gives `arithmetic`.

On a width of 20 mm a 1 mm error in rise changes the tilt by 5 percentage
points. To judge only wider parts use `width.stretches_above(mm(300))`.

**Paired places can invent a tilt.** `paired_gap` joins equal fractions of the two
sides. On a slide that falls 40 % and is 600 mm wide, a partner 60 mm too far along
looks like a tilt of 4 %. This matters on a slide and hardly on a walk. Compare
`paired_gap` with `nearest_gap` there. If they differ much, cut the rims so that
their ends correspond. Heights at the *nearest* place opposite would be better.
They jump where the nearest place jumps, and then the greatest value can be one that
is approached and never reached. That is the next design, if slides need it.

### Where both are true for a stretch

`profile.stretches_below(limit)` gives the parts of a walk where the value is
strictly below a limit, as profiles, in order. `stretches_above` gives the parts
strictly above. Two conditions at once need nothing more than `between`.

**Before**, `both_sample` tests local slope and width halfway between readings.
It can miss a crossing. The rule below under "after" uses the fall over the
next meter instead of local slope. In Python:

```python
width = paired_gap(walk.left, walk.right)
line = heights(walk.left)
longest, run, before = mm(0), mm(0), mm(0)
for spot in width.readings():
    half = (before + spot.after) / 2
    if spot.after > before:
        if width.at(half).value < mm(900) and line.rate_at(half) < -0.06:
            run = run + (spot.after - before)
        else:
            run = mm(0)
    longest = max(longest, run)
    before = spot.after
return check(longest <= max_run_mm)
```

In TypeScript:

```typescript
const width = pairedGap(walk.left, walk.right);
const line = heights(walk.left);
let [longest, run, before] = [mm(0), mm(0), mm(0)];
for (const spot of width.readings()) {
  const half = before.plus(spot.after).dividedBy(2);
  if (spot.after > before) {
    const both = width.at(half).value < mm(900) && line.rateAt(half) < -0.06;
    run = both ? run.plus(spot.after.minus(before)) : mm(0);
  }
  longest = longest.max(run);
  before = spot.after;
}
return { value: longest };
```

In Rust:

```rust
let (width, line) = (paired_gap(walk.left()?, walk.right()?)?, heights(walk.left()?)?);
let (mut longest, mut run, mut before) = (mm(0.), mm(0.), mm(0.));
for spot in width.readings()? {
  let half = (before + spot.after) / 2.;
  if spot.after > before {
    let both = width.at(half)?.value < mm(900.) && line.rate_at(half)? < -0.06;
    run = if both { run + (spot.after - before) } else { mm(0.) };
  }
  longest = longest.max(run);
  before = spot.after;
}
Ok(measured(longest))
```

**After:**

```python
width = paired_gap(walk.left, walk.right)
longest = Length.zero()
for steep in heights(walk.left).change_over(m(1)).stretches_below(mm(-60)):
    if steep.length() == mm(0):
        continue
    start = steep.at(mm(0)).after
    for both in width.between(start, start + steep.length()).stretches_below(mm(900)):
        longest = max(longest, both.length())
return check(longest <= max_run_mm)
```

```typescript
const width = pairedGap(walk.left, walk.right);
let longest = mm(0);
for (const steep of heights(walk.left).changeOver(meters(1)).stretchesBelow(mm(-60))) {
  if (steep.length() <= mm(0)) continue;
  const start = steep.at(mm(0)).after;
  for (const both of width.between(start, start.plus(steep.length())).stretchesBelow(mm(900))) {
    longest = longest.max(both.length());
  }
}
return { value: longest };
```

```rust
let width = paired_gap(walk.left()?, walk.right()?)?;
let mut longest = mm(0.);
for steep in heights(walk.left()?)?.change_over(meters(1.))?.stretches_below(mm(-60.))? {
  if steep.length() == mm(0.) { continue; }
  let start = steep.at(mm(0.))?.after;
  for both in width.between(start, start + steep.length())?.stretches_below(mm(900.))? {
    longest = longest.max(both.length());
  }
}
Ok(measured(longest))
```

Here "steep" means that the next meter falls more than 6 cm. A stretch of window
starts ends 1 m before the ground that it covers. A single start contributes
zero to the longest run, so skip it before calling `between`.

- **The test is strict.** Each returned section includes both ends, so its
  `max()` can equal the limit for `stretches_below`. Two sections touching at
  the limit stay two. Their lengths add up to the share times the length.
- **On a profile of length zero** return the profile if its value passes the
  strict test, otherwise an empty list. On a longer profile omit sections
  whose ends have the same offset.
- **An empty list is an answer.** A missing height needed for any value gives
  a gap instead.
- **It also answers a question of today:** the longest narrow part. `share_below`
  only gives the sum of all narrow parts.
- **The ends are exact on both kinds of profile.** A height crosses a limit where a
  linear equation says, a gap where a quadratic one does.

### Sum and difference

Not recommended yet. Most wishes have an answer already.

| Wish | Today |
| --- | --- |
| Path above the stream beside it | `height_above(path, stream)` |
| Water depth | `height_above(level, bed)` |
| Headroom over a path, with 2.1 m to spare | `height_above(branch, path)` against a limit |
| How much of the walk tilts more than 5 % | **Open.** It is the share where *rise − 0.05 × width* is above zero |

If that last one comes up in a rule, add `along_mix(p, q, times)` for *p + times · q*.
Plus one is the sum and minus one the difference. A rule would write
`rise.plus(width, times=-0.05)` in Python, `rise.plus(width, -0.05)` in TypeScript and
`rise.plus(width, -0.05)?` in Rust. Today it is a loop over the readings of both, as
for the tilt. The result is a length, its places are those of `p`, and it needs no
division, so a width of zero is no special case. It shares its merge with
`along_ratio`.

### Which extremes have a closed form?

On one piece a height is *a + bt*. A gap is the length of a vector that is affine in
*t*, so it is the square root of a quadratic.

| Combination | Extremes inside a piece | Crossing a limit | Mean | Verdict |
| --- | --- | --- | --- | --- |
| Height ± height, a change, a change twice | None, so the ends | Linear | Mean of the ends | **Build** the change |
| Height ÷ gap | One place, from a linear equation | Quadratic | Closed, with an inverse hyperbolic sine | **Build** the extremes |
| Height ± times · gap | One place, from a quadratic | Quadratic | Closed | When asked |
| Height ÷ height | None, so the ends. Poles where the lower one is zero | Linear | A logarithm | When asked |
| Gap ÷ gap | Up to two, from a quadratic | Quadratic | None in elementary terms | When asked |
| Gap + gap | One minimum, no simple form. The sum is convex | A quartic | Closed | Leave out |
| Gap − gap, also the change of a gap | Several. Three turned up in random trials | A quartic | Closed | Leave out |

The second row is the pleasant surprise. Write the gap as √(*At² + Bt + C*). The
*t²* terms of the derivative cancel, and what remains is linear:

*t* = (*aB*/2 − *bC*) / (*bB*/2 − *aA*)

In 20,000 random pieces no dense sample beat the two ends and this place.

**What we promise.** For what we build, an extreme is worked out at a place that a
formula gives, with no sampling and no step to choose. Coordinates round to 1 µm as
they do for every profile. The estimate of less than 0.001 µm of binary rounding
in a change is for local calculations with heights and accumulated offsets
within 10 km and slopes at most 10 to 1. It excludes error from summing
edge lengths. A walk can double back many times inside a small map. Its accumulated offsets lose precision as
they grow, so this estimate does not cover arbitrarily long walks.

**What we would promise for the last two rows:** the value to within 1 µm, by halving
the piece until bounds on both sides meet. Not the place, which can jump between
nearly equal ones. That is a second kind of promise for a question nobody has asked
yet. Until then these combinations stop the rule.

## In the engine

**A change is today's merge with other arguments.** `height_above` walks the edges of
two sides together. `change_over` walks the edges of one side together with the same
edges moved back by `w`. The pieces stay affine, so the code that answers the
questions does not change. What is new is where a place is: a piece has to know how
far `at` and `beside` lie from its offset. A profile of length zero is new as well.

**A ratio** merges two lists of pieces and looks at two ends and one place on each.
**Stretches** are sections, and sections already share the edges.

### Text for the contract

For the table in [Profiles along lines](../contract.md#profiles-along-lines):

| Word | Answer |
| --- | --- |
| `along_change(profile, over)` | A profile of end height minus start height. Its length is the stretch length less the effective window length. The first place is the start of the window and the second is its end |
| `along_stretches(profile, how, value)` | A list of profiles in walking order, each a closed section. 0 strictly below value, 1 strictly above. An empty list if there is none |
| `along_ratio(top, bottom, how)` | A list of two readings at the same offset, top then bottom. 0 for the least ratio, 1 for the greatest. On ties take the first offset after applying the tip rule below |

Below it:

> `along_change` takes field 1 or 2, or a change of one. `over` is finite and
> positive, in micrometers. More than 1 µm beyond the stretch gives `too_short`.
> Otherwise use the smaller of `over` and the stretch length for interpolation,
> slope times length, the profile length and both places. When both ends
> lie on one edge use its slope times that effective length. A window
> spanning the stretch gives a profile of length zero. Minimum, maximum,
> mean and a reading at zero give that window. A share is 0 or 1 and a
> rate gives `too_short`.
>
> Each window needs only the values at its two ends. Summaries and slices
> apply this test to the windows they cover. A second change applies it
> recursively at both ends. A missing height needed for an end gives
> `missing_height` on its line.
>
> `along_stretches` needs every profile value on the stretch. Each section
> includes both ends, so its maximum for a below test or its minimum for
> an above test can equal the limit. Sections touching at the limit stay
> separate. On a profile of length zero return that profile alone if its
> value meets the strict test, otherwise an empty list. On a longer profile
> omit sections whose ends have the same offset.
>
> `along_ratio` takes a height field or a change as `top` and field 0 or 3
> as `bottom`. Both must have the same first list of lines. Disjoint profiles
> give `too_short`. A single common offset of positive width gives
> the ratio there.
>
> Split a piece where the sides cross inside it, at an isolated zero of the
> width, before the next two paragraphs. Each part then has that place as
> an end.
>
> A tip is an isolated meeting of the sides at an end of a piece. If
> `top` is zero there, omit the tip. The limiting ratio is constant on
> that piece. Take both readings, values and places together, at its
> other end. If that end is a tip too or less than 1 µm wide, the piece
> has no width and gives `arithmetic` about the first line on the left.
> Otherwise keep the whole taper apart from the tip, even where its
> width is below 1 µm.
>
> Give `arithmetic` about the first line on the left for nonzero `top`
> at zero width, a piece narrower than 1 µm throughout, or no offset
> left after omitting tips.
>
> A profile of the wrong field or from another walk gives −1 with no reason, which stops
> the rule.
>
> Charge 160 steps for each piece that a change makes and for each that a ratio compares,
> and 80 for each that stretches visit. Pieces made by changes count towards the limit
> of 1,000,000 kept pieces. Stretches count towards the 2,000,000 readings.
> `along_budget` and `along_steps` apply to all three.

The charges are a first guess from the merge of today. The pull request that builds a
word sets them from its own timing.

The message for −1 without a reason now says "the profile is too large or from another
judgement". It needs "or the two follow different walks".

Words are only added, so `words_of_core` stays at 3 and no existing rule changes its
answer. A host without the words cannot load a rule that uses them. The names are
[experimental](rule-stability.md#experimental), as all of profiles are.

### Edits

A profile already counts all its lines as read, whichever part a rule looks at. The
new words take profiles and read nothing else, so an edit wakes the same judgements
as now. A window does not narrow that. Moving one point of a line judges the line again
as a whole, in linear time.

Keep the profile if you ask again. The engine remembers only the last one that was
opened, and a tilt opens two.

### Judging in pieces

Nothing changes. The words follow no link and search nothing, so they need no `reach`
and no coverage, and add nothing to what a piece has to contain. A piece has complete
rows, so a window never ends at the edge of a piece. The planner takes its inputs from
the links and searches that a module imports, and these are neither. Only the steps are
counted per piece, as for all words.

What could go wrong is a chain of several lines where one is missing. That is a
missing link, and it has its own reason before a profile exists.

## Tests in Rust

Beside `along.rs`, with small lines and answers worked out by hand.

For `along_change`:

- `a_window_ends_at_a_bend`. Flat for 3 m, down 0.8 m over 4 m, flat for 3 m. Over 5 m the
  greatest fall is 800 mm, first at 2 m, where nothing is drawn.
- `one_wrong_height_adds_at_most_itself`. The spike from the table: 40 % on the edge, 220 mm over 1 m.
- `one_straight_edge_points_at_its_start`, forwards and backwards, whole and sliced.
- `a_window_as_long_as_the_line_is_one_window`, also 1 µm longer. Check the same change, length and both places. 2 µm longer is `too_short`.
- `windows_of_a_slice_and_a_slice_of_windows`. `first` before and after the change differ.
- `a_window_steps_over_an_unknown_height`. `at` answers with both ends known. A summary fails only if a window needs the missing height.
- `one_window_needs_only_its_ends`. Over exactly 5 m with heights 500 mm, unknown, 0 mm,
  `at(0)`, `min`, `max` and `mean` all give −500 mm.
- `only_the_ends_through_two_changes`. At each meter the heights in mm are
  500, unknown, 300, unknown, 0. Two changes over 2 m give −100 mm.
  A slice of the first change that needs the height at 1 m gives `missing_height`.
- `twice_finds_a_spike`. Value −40 mm, `beside` on the spike, zero on an even slope.
- `a_chain_in_parts_gives_the_same_bits`. One line, and the same in eight with some reversed.
- `a_gap_has_no_change`. −1, and `why` is −1.
- `dense_samples_never_beat_it`, on random lines with a fixed seed. Also one run against the exact loop.

For `along_stretches`:

- `stretches_add_up_to_the_share`, on heights and on gaps, below and above.
- `touching_the_limit_makes_two`. Each maximum equals the limit. A level stretch at the limit makes none.
- `one_start_adds_no_length`. A qualifying point gives one section and contributes zero to the run.
- `both_at_once`. Two profiles with known crossings, cut with `between`.
- `an_unknown_height_is_no_empty_list`.
- `a_gap_dips_below_within_one_edge`. Ends from the quadratic equation, without a drawn place.

For `along_ratio`:

- `steepest_between_two_drawn_places`. The place from the formula, by hand.
- `a_tip_has_the_tilt_of_its_edge`. Try the 10 % taper both ways. Check values and places at the nonzero end.
- `a_step_without_width_has_no_verdict`. Also check a tip at each end and a taper ending below 1 µm.
- `sides_that_cross_inside_a_piece`. Rise from −100 mm to 100 mm while the width goes from 995 mm through zero to 995 mm. The least tilt is at the start, the greatest at the end, never at the crossing.
- `one_common_offset`. A positive width gives a ratio there. A lone tip gives `arithmetic`.
- `kerbs_on_each_other_have_no_verdict`.
- `another_walk_stops_the_rule`, also for the same lines in another order.
- `trimmed_profiles_meet_where_both_exist`, and `too_short` if they do not meet.
- `swapping_the_sides_changes_the_sign`, on sides of equal length.

For all three: the steps are charged before the work, running out stops without a reason,
and a handle from an earlier judgement gives −1. `tests/along.mjs` compares the bits with the
page, and one rule for each word runs in three languages on the same map.

## Order of work

Each step is one pull request and is useful if the next one never comes.

1. **Loops and timing.** Add surveyed heights and the loops of this page to `bench/along`.
   Put the exact window and the fall within a window into `docs/geometry.md` as recipes,
   with the 4,999.97 mm trap. No new word. Authors have a right answer from here on.
2. **`along_change` in the engine,** with its tests, its text in the contract and its line in
   `tests/contract/core-3.txt`. The Rust library has it, since that is one function.
3. **`change_over` in Python and TypeScript.** The compiler, `lox find` (also for "window",
   "grade" and "average slope"), `lox explain` and `lox profile`. One park rule in three languages
   replaces the recipe.
4. **The spike as a recipe** and a park rule. No engine code.
5. **`along_stretches`,** in the engine and the three libraries, with "both at once" in the docs.
6. **`along_ratio`,** the same way, with the first rule that needs a tilt. Until then the loop
   over the readings will do, with a sentence on what it can miss.

Then wait. `along_within`, `along_mix`, heights at the nearest place opposite and anything
with two gaps each need a rule that asks for it.

## To decide

Eddie accepted these decisions.

1. A window more than 1 µm longer than the stretch gives a gap, `too_short`. Use
   `min(m(5), line.length())` to judge a shorter chute in full.
2. Steps 2 and 3 stay separate. The engine and Rust come first, then Python and TypeScript.
3. Keep `along_change`, `along_stretches` and `along_ratio` and their library names.
   In particular, `change_over` returns a signed length.
