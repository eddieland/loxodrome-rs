# What a gap measures

**Choose the meaning in the call.** The same 850 mm rule can pass or fail depending on what counts as opposite. There is no default. Both choices work in plan, with distances and weights along the first bank.

* **`nearest_gap(left, right)`** measures from each place on the left to the closest place anywhere on the right. Choose this for clearance, including when replacing a loop over nearest places. The match can jump to another arm of the stream. Reversing the walk changes where it starts. Swapping banks can change the greatest gap and the mean.
* **`paired_gap(left, right)`** measures between places the same fraction of the way along each bank, with the ends paired to minimize the sum of their distances. Choose this when corresponding ends and progress matter. It never gives less than the nearest distance at the same place. A detour can pull the match away from the pinch.

### What a minimum rule would miss

These are [tested plans](../../tests/test_along.py). Distances are in meters, rounded here.

| Plan | Nearest | Paired | Consequence |
| --- | ---: | ---: | --- |
| One bank takes a detour before a pinch | 0.50 | 1.345 | Pairing passes an 850 mm clearance rule. The actual pinch is 9 m into a 12 m walk. |
| An unrelated arm returns close to the start | 0.10 | 1.00 | Nearest fails the same limit even if only the matching stretches matter. |
| Two banks open from a point | 0 | 0 | Both find the tip. Neither answers a question about usable room farther in. |
| The same opening with 1 m left out at each end | 0.60 | 0.75 | A 700 mm limit separates the two meanings. |
| Very uneven drawing, once whole and once in eight parts each | 0.50 | 0.50 | Both find the pinch at 5 m. The old loop reports 1.63 m and passes 850 mm. |

On the last plan the first bank has no drawn position between 1 and 10 m. Splitting the lines and reversing individual parts changed none of the five answers for either definition. The [timings](README.md) include a control where the loop gets the minimum right.

### What happens at one spot

Consider these plans in meters, walking from the first end. The second bank runs alongside the first.

| Plan | Where on the first | Paired | Nearest | Difference |
| --- | --- | ---: | ---: | ---: |
| From a point to (4,0) and (4,3) | (2,0) | 1.500 | 1.200 | 0.300 |
| (0,0) via (4,0) to (4,4), (0,1) via (3,1) to (3,4) | (2,0) | 1.118 | 1.000 | 0.118 |
| Same bend, at the kink | (4,0) | 1.414 | 1.414 | 0 |
| (0,0) to (4,0), (0,1) to (2,1) | (2,0) | 1.414 | 1.000 | 0.414 |

The first plan starts at zero. On parallel banks of unequal length the discrepancy halfway is unbounded as the length difference grows. Neither question requires a centerline or a tangent at the kink.

# How far apart are the banks?

The sketches below preserve what the readers saw. Their `gap` became `paired_gap` in Python and Rust and `pairedGap` in TypeScript. To ask about clearance instead, write `nearest_gap` or `nearestGap`. The rest of form A works for either.

We tried three ways to ask the same questions. For each, read down the block for the least gap, greatest gap, mean by length, share of length below 2 m, gap 3 m in, least over the first 10 m, greatest after leaving out 1 m at each end, and fastest absolute change per meter. Each line is the measurement in a rule. A single line or a sequence makes a bank. The first bank sets the distances. A reading has value, at, beside and after. The mean is a length and the share and rate are ratios. A missing or empty stretch ends the rule without a verdict, with a reason. Rust hands that on with `?`.

## A. Ask a profile

```python
gap(left, right).min()
gap(left, right).max()
gap(left, right).mean()
gap(left, right).share_below(meters(2))
gap(left, right).at(meters(3))
gap(left, right).first(meters(10)).min()
gap(left, right).trim(meters(1)).max()
gap(left, right).max_rate()
```

```typescript
gap(left, right).min()
gap(left, right).max()
gap(left, right).mean()
gap(left, right).shareBelow(meters(2))
gap(left, right).at(meters(3))
gap(left, right).first(meters(10)).min()
gap(left, right).trim(meters(1)).max()
gap(left, right).maxRate()
```

```rust
gap(left, right)?.min()?
gap(left, right)?.max()?
gap(left, right)?.mean()?
gap(left, right)?.share_below(meters(2.0))?
gap(left, right)?.at(meters(3.0))?
gap(left, right)?.first(meters(10.0))?.min()?
gap(left, right)?.trim(meters(1.0))?.max()?
gap(left, right)?.max_rate()?
```

## B. Pass a question

```python
ask(gap(left, right), least())
ask(gap(left, right), greatest())
ask(gap(left, right), mean())
ask(gap(left, right), share_below(meters(2)))
ask(gap(left, right), at(meters(3)))
ask(gap(left, right), first(meters(10)), least())
ask(gap(left, right), trim(meters(1)), greatest())
ask(gap(left, right), max_rate())
```

```typescript
ask(gap(left, right), least())
ask(gap(left, right), greatest())
ask(gap(left, right), mean())
ask(gap(left, right), shareBelow(meters(2)))
ask(gap(left, right), at(meters(3)))
ask(gap(left, right), first(meters(10)), least())
ask(gap(left, right), trim(meters(1)), greatest())
ask(gap(left, right), maxRate())
```

```rust
ask(gap(left, right), least())?
ask(gap(left, right), greatest())?
ask(gap(left, right), mean())?
ask(gap(left, right), share_below(meters(2.0)))?
ask(gap(left, right), at(meters(3.0)))?
ask(gap(left, right), first(meters(10.0)), least())?
ask(gap(left, right), trim(meters(1.0)), greatest())?
ask(gap(left, right), max_rate())?
```

## C. Compose functions

```python
least(gap(left, right))
greatest(gap(left, right))
mean(gap(left, right))
share_below(gap(left, right), meters(2))
at(gap(left, right), meters(3))
least(first(gap(left, right), meters(10)))
greatest(trim(gap(left, right), meters(1)))
max_rate(gap(left, right))
```

```typescript
least(gap(left, right))
greatest(gap(left, right))
mean(gap(left, right))
shareBelow(gap(left, right), meters(2))
at(gap(left, right), meters(3))
least(first(gap(left, right), meters(10)))
greatest(trim(gap(left, right), meters(1)))
maxRate(gap(left, right))
```

```rust
least(gap(left, right))?
greatest(gap(left, right))?
mean(gap(left, right))?
share_below(gap(left, right), meters(2.0))?
at(gap(left, right), meters(3.0))?
least(first(gap(left, right), meters(10.0)))?
greatest(trim(gap(left, right), meters(1.0)))?
max_rate(gap(left, right))?
```

## Ninth question

Three fresh agent readers saw only these sketches, one language each. Take the first 12 m, leave 1 m off both ends of that stretch, and find the share under 850 mm. These were paper trials. Each wrote one expression per form, with no corrections. Here are the drafts in order A, B, C.

```python
gap(left, right).first(meters(12)).trim(meters(1)).share_below(meters(0.85))
ask(gap(left, right), first(meters(12)), trim(meters(1)), share_below(meters(0.85)))
share_below(trim(first(gap(left, right), meters(12)), meters(1)), meters(0.85))
```

```typescript
gap(left, right).first(meters(12)).trim(meters(1)).shareBelow(meters(0.85))
ask(gap(left, right), first(meters(12)), trim(meters(1)), shareBelow(meters(0.85)))
shareBelow(trim(first(gap(left, right), meters(12)), meters(1)), meters(0.85))
```

```rust
gap(left, right)?.first(meters(12.0))?.trim(meters(1.0))?.share_below(meters(0.85))?
ask(gap(left, right), first(meters(12.0)), trim(meters(1.0)), share_below(meters(0.85)))?
share_below(trim(first(gap(left, right), meters(12.0)), meters(1.0)), meters(0.85))?
```

All nine got the order and conversion right. Nobody saw `mm` in the sketches. All expected a unit check, and two pointed out that `meters(850)` still type checks. All expected no verdict under 12 m but found clipping unclear. All three chose A. They read it left to right, wondered whether B accepts two modifiers and had to work outwards to follow C. The sketches showed A first and this small trial tells us little about people new to programming.

B also exposed a mistake in the sketch. The Rust draft followed our varying argument count for `ask`. An ordinary Rust function cannot do that. The form would need a tuple or a macro such as `ask!(…)`.

The question as it reads now, with the full 12 m required, is

```python
paired_gap(left, right).first(meters(12)).trim(meters(1)).share_below(mm(850))
```

For a shorter bank, `first` gives no verdict. Replace it with `up_to` (`upTo` in TypeScript) to take as much as there is. Both apply to the current walk and leave the original matches alone. If trimming leaves nothing the result is `too_short` either way.

The author example now shows `mm(850)`. The Python and TypeScript libraries also suggest it on a unit error. Rust takes `mm(850.0)`. A bare number or a weight in its place fails the type check. The [park example](../../tests/park/rules/post_passage.py) uses two lines of Python to get the minimum and show both places.

We [ran that question](../../tests/test_along.py) on a stream opening from a point. Its banks end at (16,0) and (16,4) in meters. At distance *s* the gap is *s*/4. The stretch runs from 1 to 11 m and the gap reaches 850 mm at 3.4 m. The answer is 2.4 m out of 10 m, or **24%**. The same question on the four-meter bank above gives no verdict.
