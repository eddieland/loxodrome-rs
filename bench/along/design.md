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

## Asking about part of a strip

Three readers tried method chains, a function taking several questions, and nested functions in paper sketches. All three chose method chains. The exercise exposed two points to explain in the docs. Say whether a shorter strip is allowed and show the threshold as `mm(850)`.

The question as it reads now, with the full 12 m required, is

```python
paired_gap(left, right).first(meters(12)).trim(meters(1)).share_below(mm(850))
```

For a shorter bank, `first` gives no verdict. Replace it with `up_to` (`upTo` in TypeScript) to take as much as there is. Both apply to the current walk and leave the original matches alone. If trimming leaves nothing the result is `too_short` either way.

The author example now shows `mm(850)`. The Python and TypeScript libraries also suggest it on a unit error. Rust takes `mm(850.0)`. A bare number or a weight in its place fails the type check. The [park example](../../tests/park/rules/post_passage.py) uses two lines of Python to get the minimum and show both places.

We [ran that question](../../tests/test_along.py) on a stream opening from a point. Its banks end at (16,0) and (16,4) in meters. At distance *s* the gap is *s*/4. The stretch runs from 1 to 11 m and the gap reaches 850 mm at 3.4 m. The answer is 2.4 m out of 10 m, or **24%**. The same question on the four-meter bank above gives no verdict.
