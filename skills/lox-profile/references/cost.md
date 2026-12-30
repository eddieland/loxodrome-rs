# What costs time?

- **Repeated reads.** Cache an invariant field, list or length once
  inside the path needing it. A loop that asks for every vertex on
  every step can do quadratic work. Check the repetition counts.
- **Nested loops.** Double the number of neighbours or vertices.
  Roughly four times the work suggests comparing every pair.
  Check whether a single scan will do. Keep ties, repeats and order.
- **Search.** Check the largest candidate sets and repeated searches.
  A smaller radius can hide required answers. Keep the declared
  reach and full allowed range. Use direct distances for known partners.
- **Outliers.** Inspect long shapes, cycles and missing exits. Fix a
  runaway loop before proposing more fuel or memory. Explain any
  justified budget change to the reviewer.
- **Startup.** If most time goes into starting the module or writing
  the report, a small change to one expression may be invisible.

For comparable counts, inspect the JSON under `rules` and `cost`.
The first thing pays startup and is left out. Compare `steps`,
`words` (engine calls) and `positions` per thing. The weighted `ns`
is an estimate, never elapsed time. Keep `ms`, `runs_ms` and `noise`
for timing. Line costs come from samples.

```sh
lox profile rules/bin_fill.py --map map.json --json
```

Successful profiles replace the previous comparison in `target/profile/`.
Copy it before another experiment. Use `--against` with the saved
module for alternating timings or its JSON for a weaker comparison.
Use an ordinary build for distribution.

Read `across` for work repeated while judging different things on one
map. Read `again` for repeats within one judgement. The estimated
milliseconds in `across` cover the repeated calls alone. When
`repeats_lower_bound` is true the profiler ran out of room for new
questions. It still counts calls. Check `untracked` before drawing
conclusions from a low repeat count. Never keep a handle or a dictionary
in a rule between judgements.
