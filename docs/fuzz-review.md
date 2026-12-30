# Six seeds in the park and survey folders

**46 true failures, 0 false failures, 19 advisories and 132 example-coverage notices.**
Eight rules failed at least once. The tables separate rule failures from gaps in the examples.
Each count is one report per rule, check and seed, or one source location per seed for numbers.
The review covers **10,143 maps** in `tests/park` and `tests/survey`.
Of the 210 rule runs, 12 remained incomplete. No incomplete run counts as a pass.

I used seeds **17, 61, 103, 29, 137, 4099**, in that order, on the rules from `3f0a273`. For example,

```bash
uv run lox fuzz tests/park --seed 17 --seconds 45 --json
uv run lox fuzz tests/survey --seed 17 --seconds 45 --json
```

Each rule starts at case 0 and stops at a failure or 64 maps. The folders pick one source per stem.
I replayed short runs on the individual file with the same seed and 45 seconds, counting that stream
once. I checked the keys after undoing the rename, compared the two answers and read the stopping line
or the responsible expression for each report. The park contributed 9,375 maps and every failure.
The survey folder contributed 768 maps and six notices about the same number in `chute.exit`.

I also ran all 174 Python rule and seed combinations separately. The 10,119 maps gave the same
case and check counts, failures, advice and accepted numeric edits as the completed folder streams.
For the 24 completed Rust and TypeScript runs I loaded fresh modules from the cross-host build.
Each reproduced the same check, case number and reduced map.

## Would this be a real failure?

| Rule | Check | Reports | True failure? | Why |
| --- | --- | ---: | --- | --- |
| `post.clear` | `ids` | 4 | Yes | Case 32 at seeds 61, 29 and 137 and case 52 at seed 4099. A tied frame with an unknown post list gives `missing_link`. Seeing the frame with a known list first gives a 0 mm finding on the same post. |
| `post.rope` | `ids` | 6 | Yes | A tie at the nearest end changes which line the rope follows first. The measured lengths change, as shown below. |
| `post.keeps` | `repeat` | 6 | Yes | Case 0. Its static counter survives judgement. The same post changes from a finding of 2 to a pass. |
| `post.doubles` | stop | 6 | Yes | Case 0. Doubling a signed 64-bit integer 64 times overflows even with a single post. |
| `post.fills` | stop | 6 | Yes | Case 0. The loop for toddlers never changes the age group and exhausts the step allowance. |
| `post.stops` | stop | 6 | Yes | Case 0. A lone post carries no frames. Indexing the first one traps. |
| `slide.offset` | stop | 6 | Yes | Case 0. Two links to the same post are valid. The loop emits twice for that partner without distinct stations. |
| `slide.total` | stop | 6 | Yes | Case 19. Four links to one post give a repetition count of 3 − 4. The measurement rejects −1. |
| `chute.surveys` | `omit` | 6 | No, advice | Case 0. Removing a height gives a measured 1 on previously surveyed crossings. The rule explicitly asks for missing surveys. |
| `post.clear` | `ids` | 6 | No, advice | Cases 9, 9, 9, 1, 2 and 9 in seed order. The name of the frame changes. The post key, position, reading and 1,500 mm limit are identical. |
| `post.passage` | `ids` | 6 | No, advice | Case 1 at seed 29, case 6 otherwise. The two pins of the same nearest gap trade places. The post, distance and 1,000 mm limit agree. |
| `post.rope` | `ids` | 1 | No, advice | At seed 61, case 9 moves only the end pin of a 24 m rope. The later change of length still fails. |

The stops in `post.doubles`, `post.fills` and `post.stops` and the state in `post.keeps` are deliberate
test fixtures. A genuine stop in a fixture is still a correct diagnostic. The rename in `post.clear` at
seed 61 is worth replaying. Case 9 only changes a name. Case 32 changes the verdict.

| Seed | 17 | 61 | 103 | 29 | 137 | 4099 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rope case | 38 | 26 | 19 | 3 | 3 | 18 |
| Before, m | 22 | 18 | 11 | 20 | 11 | 20 |
| After, m | 21 | 19 | 16 | 11 | 12 | 11 |

## Did the examples really accept these numbers?

**Yes at all 22 locations.** I changed the source and rebuilt each of the 34 distinct edits independently.
Every changed rule compiled and passed its existing examples. That accounts for all 204 accepted
changes across the six seeds. An edit can leave the rule equivalent, and a passing example need
not assert its exact reading. Below are the surviving alternatives at each Python line and column.
Each location gave the same alternatives on all six seeds.

| Rule | Check, line and column | Accepted | True? | Why the examples allow it |
| --- | --- | --- | --- | --- |
| `chute.band` | number 9:40 | 9 mm | Yes | The tested lines cross, so even the smaller search reaches them. |
| `chute.band` | number 12:25 | −1, 1 mm | Yes | The test heights differ by much more than a millimetre. |
| `chute.crossings` | number 24:48 | 0 m | Yes | Even zero search distance includes the actual intersections. |
| `chute.ends` | number 30:44 | −1, 1 mm | Yes | Changing the floor of the fall leaves the high failures unchanged. Low falls still pass. |
| `chute.enters` | number 14:36 | 1 | Yes | Allowing one self-crossing produces no new failing example. |
| `chute.enters` | number 22:45 | 2, 4 m | Yes | Neither exclusion distance changes a required drop finding. |
| `chute.exit` | number 10:34 | 9, 11 m | Yes | The survey examples are 2 and 12 m long. Neither tests the 10 m boundary. |
| `chute.shade` | number 14:29 | −1° | Yes | The end bearing still supplies the expected maximum in the failing examples. |
| `chute.steep` | number 19:13 | −2, 0 | Yes | Each failing slope beats both starting values. |
| `chute.steep` | numbers 20:21 and 20:32 | 1 at each | Yes | Both initial pins are replaced when a steeper segment wins. Each index was changed separately. |
| `chute.steep` | number 23:70 | 0, 2 mm | Yes | The examples span metres and never need the 1 mm minimum run. |
| `chute.surveys` | number 9:44 | 0 m | Yes | The frame crosses the chute even with zero search radius. |
| `chute.surveys` | number 11:42 | −1 | Yes | A known survey still passes the maximum of zero. |
| `pit.sides` | number 14:18 | −1, 1 mm | Yes | A real side beats the initial maximum. |
| `pit.sides` | number 15:21 | −2, 0 | Yes | The first winning side replaces the initial pin. The separate closing-side index stays fixed. |
| `post.apron` | number 9:43 | 1, 3 m | Yes | Both example slides are exactly 1 m from the post. |
| `post.apron` | number 15:61 | 2 m | Yes | A wider search still finds the pit only beside the left slide. |
| `post.clear` | number 17:33 | 299, 301 mm | Yes | The examples miss the half-millimetre neighbours of 300 mm. |
| `post.depth` | number 11:15 | −1, 1 | Yes | The example chains that fail are deeper than either initial depth. |
| `post.pair` | number 5:17 | 3 m | Yes | The wider search still gives the same close pairs. The compiler rejects 1 m against the declared 1.5 m range. |
| `slide.gap` | number 9:16 | −1, 1 mm | Yes | Larger measured gaps replace the initial worst distance before any failure. |

## What remained open

| Rule | Check | Reports | True? | Why |
| --- | --- | ---: | --- | --- |
| `post.counts` | Time | 6 | Yes | This fixture loops on purpose until its share is used up. The following rules still ran. |
| `slide_early.ts` | Build | 6 | Yes | The fixture calls `howMany` while declaring an example. The compiler rejects it at line 11. |

Four short map runs finished on replay. These were `chute.crossings` at seed 61, `chute.shade`
at 61 and 29, and `chute.drops` at 103. Three further replays completed number checks for
`chute.steep` at 17, `chute.enters` at 103 and `post.clear` at 4099. These runs treated unreached exceptions as coverage information. The current search marks them incomplete.
A missing branch can be compiler-generated. The three Rust sources selected in the park supply no literal sites.

For a separate check, the same six seeds ran on `example/playground` and `example/nightly`.
All **1,536 maps** completed without failures, advisories or example notices. These maps are outside the totals above.

## First attempt at bounding generated maps

These historical results compare `954d37f` with `4f01e1e` on the same 100 park sources.
That first fix used three fixed distances for plain numbers. The comparison below missed a
regression in rules that compare a length after converting it to a number.
Each source got its own 64-case search with each of seeds 17, 61 and 103. I ran the 32 Python
files directly and used the built modules with the park schema for Rust and TypeScript.
Each run had 40 seconds except the deliberate loop in `post_counts.ts`, which had 1.5 seconds.
That loop and the build error in `slide_early.ts` account for the same six unfinished runs on
both sides. The new generator had zero schema refusals in the park.

| Across 300 runs | Before | After |
| --- | ---: | ---: |
| Maps exercised | 17,254 | 16,939 |
| Failures | 29 | 35 |
| Advisories | 36 | 30 |
| Suggested examples, counted by alternative | 30 | 30 |

All 29 failures kept their source, seed, check and case index. Six ID advisories became
measurement failures in `post.strip` at the same indices, shortening those searches.
In all three languages the reduced witnesses change from four crossings to three at seed 17
and from two to one at seed 103. The other 30 advisories kept their source, seed, check
and direction. The Rust `chute.surveys` height omission at seed 61 moved from case 5 to 12.

All 30 suggested alternatives survived. Of 171 accepted source edits counted by location,
value and seed, 167 appeared on the first run. Repeating `post.strip` with `--skip ids`
reached the other four, changing the zero to −1 in Python and TypeScript at seeds 17 and 103.

For `walk.pace`, each pair of examples used the limit and one above it. The limits were
0, 1, ±37,998,400 and ±2⁵¹. I tried a point, a line, a polygon and lines with required
or optional heights using the same three seeds. Previously 48 of 90 searches stopped
at schema validation. All 90 finished with 64 maps each and no refusals at `4f01e1e`.

## Plain numbers used as distances

[Four regression tests](../tests/test_fuzz_maps.py) compare a rule using `.count("mm") < n`
with the same rule using `n + 1`. Each comparison had 64 cases and seeds 1, 17 and 61.
After merging `6ce8c17`, the fixed distances missed all 12 differences despite completing
every map. Using plain numbers as millimetre probes again found all 12, with zero refusals.

| Measurement | Thresholds in mm | First differing case on each seed |
| --- | --- | ---: |
| Gap between points | 300 and 301 | 11 |
| Gap between points | 1200 and 1201 | 11 |
| Line length | 900 and 901 | 3 |
| Fall along a surveyed line, using `<` | 4000 and 4001 | 3 |

For the fall, case 3 distinguishes `fall.count("mm") < 4000` from `fall.count("mm") < 4001`.
Repeating just that comparison with `>` in both rules gave the first difference at case 5
on all three seeds. Those three checks are separate from the 12 above.

The whole shape still scales to fit the schema. Repeating the 90 `walk.pace` searches
exercised all 5,760 maps without a refusal. A plain `max_turn_deg` of 30 now gives the
30° bearing on case 0. For the Python `post.strip` rule the ID check again gave advice
at cases 16, 17 and 10 for seeds 17, 61 and 103 respectively. All three searches completed
64 cases and reached the source edit on line 14.

An exception naming the forbidden zone ID `bad id` left 33 usable maps and 31 refused.
The search now reports the missing selector and exits 2. A refusal caused by reversing
rows or renaming IDs instead fails that check, with the original and changed maps in the report.
