# Would you count the slide twice?

**49 of 210 compiled slips passed every example.** On 13 of those, a small
invented map made the two readings disagree. Six involved the same choice.
Does one frame fastened twice to a post count once or twice?

## One review page from the park

```text
tests/park/rules/post_load.py
A post carries few frames for toddlers.
Examples caught 2/3   ·   1 shown   ·   0 without a witness   ·   0 incomplete   ·   0 rejected
Rule → slip   |   grid in nanodegrees, heights in mm   |   most likely first

Map 1
  slide t2_2 (0,0)──(0,1) age_group=toddlers posts=[t3_0,t3_0]
  post t3_0 ●(0,0)
  Map 1 · L17 · post.load/t3_0   Pass → Fail 2
  If somebody had counted each mounting instead of each frame, this map would tell.
  A checked example is in the JSON.
```

The reverse list gives one frame. `incoming` gives both mountings.
The six examples include two different slides but never one fastened twice.

## What the examples caught

[Run the study](../bench/slips/README.md) · [All 48 sources](../bench/slips/results.tsv)
at `9692a79`. The eight plain rewrites count separately in the totals.
All originals passed. The compiler rejected 24 of 234 single edits,
including limits expressed in the wrong unit for their name.

| Python sources | Caught / compiled | Passed examples | Map found | No witness | Stopped in fuzz |
| --- | ---: | ---: | ---: | ---: | ---: |
| 40 park | 129/172 (75%) | 43 | 10 | 32 | 1 |
| 8 plain | 32/38 (84%) | 6 | 3 | 3 | 0 |
| Together | 161/210 (77%) | 49 | 13 | 35 | 1 |

Fourteen catches were stops, including a cycle after removing a depth guard.
Counting only demonstrated differences gives **161/174 (93%)**. That
favours the examples because a bounded search can miss differences.

The [guided comparison](fuzz.md) from `lox fuzz --against` ran with seed 1,
up to 64 maps per slip plus later exception probes.
The 49 searches exercised 2,347 maps with no refusals or missed selectors.
`slide.total` stopped in a custom measurement. Each picture is the first
disagreement shrunk to a local minimum. Likelihood is a judgement
used only to order the page. With builds warm, one source took **0.61 s median**,
5.48 s at most, including replay. The full run took 53 s on four CPUs.

## Three examples worth adding

Rank each rule once using its park source. Divide catches by catches plus
misses a new example demonstrably detects. Fewer unresolved edits break
ties, then name. Each [repair](../bench/slips/test_study.py) passed the
original and caught the slip. Coordinates are metres.

| Rule | Caught | Add this drawing and expect this answer |
| --- | ---: | --- |
| `post.load` | 2/3 | Give one toddler slide two links to P. One frame passes. Counting mountings fails at two. |
| `slide.offset` | 2/3 | Slide S from (0,0) to (1,0), linked only to P at (0,2). Expect S@P to fail at 2,000 mm. Skipping the first post loses the finding. |
| `post.passage` | 3/4 | Link one slide from (0,0) to (4,0) twice to P at (0,0). Expect no finding. Counting it twice measures a zero gap to itself. |

`chute.enters`, `post.rope` and `slide.gap` also scored 75%. Small
denominators make the ranking sensitive to a single edit.

## What earns a minute of review?

Eight of 13 suggested examples worked verbatim. Moving the post farther
away in `slide.offset` and moving the first vertex in `slide.gap` gave two
more checked examples. The other three exposed distinctions the examples
didn't assert. Equal heights in `chute.band` changed silence to a pass.
In both `post.depth` sources, a slip changed **at least four** to four. Pin-only edits can also escape the comparison.

On the page's map, `lox said` gave the limit and declarations.
`lox explain` showed one entry on line 17 and said another would fail.
`lox report --record-passes` put the pass in the inspection page.
The study supplied the missing drawing and the competing interpretation.

**Recommendation — add an opt-in check to `lox fuzz`.** Start with
repeated links and omitted neighbours. Show only examples that replay
against both builds by default. Keep the other differences in JSON.
