# Make the author choose what counts

**Require a choice on each new quantity limit.** Offer **full** for the returned reading and **nearest 1 mm** (or another written step) for a rule about a displayed number. Keep old rules as agreed on 28 December. Renaming a unit should never silently change a verdict.

```text
survey z (mm)  ────────────────────┐
quantity × factor → whole base ────┤
lon,lat in ndeg → WGS84 → chords ─┼→ measure → rule code → raw return
                    └→ plane → µm ┘                         ↓ remember
                         setting × factor → compare once → report
map snapshot + modules + settings + report → kept run → measure again
```

A second rule sees the same stored inputs. A report is a poor interchange format. In the [two-rule test](../bench/rounding/hosts.json), 299.5004 mm of sand becomes 299500 µm. Subtract it from 600 and 1800 mm and both rules get half a millimetre beyond their respective limits. The kept snapshot has already lost 0.4 µm. Changing settings in memory reuses the original return, including fractions.

A constructor or a second snap can flip the answer. 1500.4996 mm rounds directly to 1500 mm. Through whole µm it becomes 1500.500 and then 1501. Even 1504.6 mm passes a 150 cm maximum directly and fails via whole mm. The same step twice is idempotent here. Decimal halves can move before the first snap (`0.5005 mm` gives 500 µm, `500.5 um` gives 501). Never remeasure a report pin to recover the verdict.

## What the grid costs

On the four [example drawings](../bench/rounding/turn.csv), 2 m north reads 1999.957, 2000.029, 2000.008 and 1999.953 mm. A full maximum splits them two each way. All four round to 2000 mm.

Plan distance, median / largest absolute difference in mm against the designed geodesic radius. Each cell has 64 random bearings from one fixed pin.

| Latitude | 1 m | 100 m | 20 km |
|---|---:|---:|---:|
| 0° | .028 / .065 | .023 / .070 | 33.036 / 33.248 |
| 60° | .020 / .045 | .024 / .060 | 32.652 / 32.757 |
| 89° | .016 / .052 | .013 / .046 | 32.555 / 32.605 |

The largest increments were 33.219 mm from projection, 69.405 µm from nanodegrees and at most 0.666 µm from plane snapping. Arithmetic after that contributed under 0.000004 µm. At 20 km even a ±0.16 mm uncertainty model would pass a maximum 1 mm short of the designed distance. [All steps and nine cells](../bench/rounding/errors.csv) include chord length, midpoint height, paired width, triangle area, bearing, share and neighbour count. These maxima describe the sample.

[123 tether returns](../bench/rounding/return.csv) lost no bits converting the report back to µm here. Reconstructing a quantity lost up to 0.4921 µm. Native, interpreted Python and page Wasm agreed on reported bits, including repeats. Separate [scalar prototypes](../bench/rounding/scalar.txt) agreed on 9,285 cases. [576 × 9 measurements](../bench/rounding/geometry-hosts.txt) also matched between Python’s native core and page Wasm in Node.

Across all sizes, the largest deviations were 0.250 mm for interpolated height after encoding whole mm, 16.549 mm for width, 573.32 m² for area, 0.00398° for direction and 0.0000615 for share. Counts stayed integral. Grid and projection moved 184 of 576 designed radius hits outside. These examples say nothing about the accuracy of the original survey.

## Which question did the author ask?

Take `AtMost("max_gap_mm", Length)` with 1500 mm. A is current. B would default to today’s `exact=True`, with rounding on request. C–E show proposed options. Read P as pass, F as finding and G as gap for **1500.03, 1500.3 and 1500.5 mm** in order.

| Policy and option | Decision | Three results | Changed / wrong pass / false alarm / gap |
|:-----------------------------|:------------------------|:--------|:----------------|
| A omit | Nearest suffix unit | P P F | 0 / 22 / 11 / 0 |
| B omit | Full reading | F F F | 33 / 0 / 0 / 0 |
| C `tolerance=mm(0.5)` | Allow 0.5 mm | P P P | 25 / 36 / 0 / 0 |
| D `uncertain="gap"` | Require agreement across ±0.16 mm | G F F | 51 / 0 / 0 / 36 |
| E `compare=nearest(mm(1))` | Fixed step, or write `compare=full` | P P F | 0 / 22 / 11 / 0 |

The last column scores [114 edge tests](../bench/rounding/edges.csv) against full readings, counting changes from A. B asks whether the reading is over. C asks whether the excess is allowed. D needs a defensible bound to tell whether the excess is measurable. A and this E ask what a whole-mm reader sees. Change to 150 cm and A flips **18/114**, accepting up to but excluding 1505 mm. The other rows keep their answers. These scores penalise even deliberate allowances against a full-reading requirement.

For equality compare the chosen values. `AtLeast` and `AtMost` accept equality, `Above` and `Below` reject it. Rounding can therefore create false alarms too. Halves go away from zero. `Band` fails strictly inside its two ends. C raises a maximum, lowers a minimum and shrinks a forbidden band. D returns a gap on overlap with both outcomes unless the author assigns the ambiguous region. Never infer equality merely from overlap.

Give each edge a known scalar exactly on it and one on either side. For A/E use 1500.499 and 1500.500, B use 1500 and 1500.001, C use 1500.500 and 1500.501, D use 1499.8, 1500 and 1500.2. Test drawings on both sides with room for the grid. Today an exact example can use `.within(mm(0.2))` on the expected finding only. Verify a pass by key. An empty list can mean a skip.

## What would change?

**Changed verdicts**, including gaps. All 37 park and 12 frozen rules were attempted, one implementation each. Four fault fixtures always stopped. Count repeated keys and both example orders. Six seeded maps concentrate on edges. The same random maps run in both packages. [Counts by rule](../bench/rounding/scores.csv) and [every change](../bench/rounding/changes.csv) include trials.

| Set | Compared | A | B | C | D | E |
|---|---:|---:|---:|---:|---:|---:|
| Park examples | 1080 | 0 | 44 | 16 | 168 | 10 |
| Park maps with reviews | 316 | 0 | 1 | 1 | 8 | 0 |
| Park random | 5322 | 0 | 250 | 48 | 416 | 49 |
| Frozen examples | 440 | 0 | 22 | 8 | 104 | 8 |
| Frozen maps | 27 | 0 | 0 | 0 | 0 | 0 |
| Frozen random | 2204 | 0 | 193 | 47 | 322 | 48 |

Against independent rational comparisons of returned values, B agrees throughout. It changes only `post.passage/P` on supplied park maps (999.983 mm against a 1000 mm minimum). But nine park rules change example verdicts. Our [trial E choices](../bench/rounding/choices.json) break “Enough” in `net.tested` by choosing full for 199.5 kg against 200 kg. A port from full readings can need the opposite repair.

**Two different truths.** On 360 random one-metre minimum checks B matched all exact integer squared distances on independently projected pins. A, C and E passed 145 short pairs. Against the intended offsets before mapping, B gave 12 wrong passes and 22 false alarms, including 11 of 24 intended equalities. A, C and E gave 135 wrong passes and no false alarms. D made no wrong calls here but withheld 192 verdicts. No policy can recover intent from those pins alone.

**Show the decision.** On each finding and requested pass or gap, show the returned value, policy, compared number or interval, both effective edges and verdict. Explain should show the same arithmetic, selector, bound and source line. For 1500.3, show “1500.3 → 1500 mm, nearest 1 mm, ≤1500, pass” or “1500.3 > 1500 mm, full, fail”. Today rounded reports can lose the fraction. [Prototype traces](../bench/rounding/explain.jsonl) cover all five.

## Moving a hundred rules

[Pinning existing choices](../bench/rounding/pinned.json) preserved all 9,389 comparisons. Converting settings to base units flipped 508 of 4,638 quantity comparisons under A and none with pinned steps. This tests the comparator, not a source rewrite.

1. Keep 0.1.x and format 3 semantics. Inventory every primary and additional limit, pin the old step, preserve explicit choices and leave counts alone. Offer E in a new source edition. An explicit step can use a new field that older readers reject. Changing the meaning of omission in modules requires a format bump. No core word changes. Keep archive format 1 and replay under original semantics, or refuse incompatible builds. Never silently reinterpret a saved run.
2. Before consent, compare all occurrences on examples and representative maps with each profile. Review changed keys, trials, gaps, missing tables, stops and limits never exercised. [Run the prototype](../bench/rounding/README.md) or use `--preview-exact` on `rules/exact-preview` (564fbfb). That branch switches even explicit rounded limits together and cannot undo a rule’s own rounding. Approve per limit, bump affected rule versions, recheck profiles, rebuild and run examples again. A change to the stable promise also needs a frozen test, change note and repair.
3. Keep a policy through overrides. Evaluate all numbers together per possible selector assignment, both ends of a link and every completion of a bound. Different numbers may prove failure in different cases. A lower bound inside a forbidden band still permits escape. Never count a gap as a pass.
4. Review [internal comparisons](../bench/rounding/audit.csv) separately. `chute.run` rounds before skipping, `pit.size` already returns a count. Flag such sites in check and explain. Compare two readings in base units or explicitly quantize both. Sort by full value then id. Pairwise “close enough” is not transitive. Keep `near` inclusive at the full radius. All [576 probes](../bench/rounding/radius.csv) excluded one float step below and included at and above the measured distance. A final allowance cannot recover excluded candidates. Recheck reach, horizon and coverage.

**Fresh reader’s objection.** With a 10 mm step, raising shared passage from 1500 to 1501 mm moves the first passing reading from 1495 to 1505. Even 1501 fails. Keeping the suffix default and showing the cutoff would avoid that trap. For E reject a step unless every permitted setting aligns, including ranges and overrides. Reject bands with no representable failure. This costs flexibility and still cannot prevent a careless choice.
