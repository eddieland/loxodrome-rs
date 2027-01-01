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

Read `again` for repeats within one judgement and `across` for the
first matching call in a later judgement on the same map. A link
written twice can give two judgements. The milliseconds in `across`
estimate the cost of the repeats found.

A low count can miss work. The profiler skips temporary lines and
their profiles. It can miss the middle height in `chute.steep` when
two reads use different geometry tickets. If `repeats_lower_bound` is
true, check `untracked` for calls beyond the history limit. If
`repeat_sites_limited` is true, some calls count without a line.
Never keep a handle or a changing dictionary between judgements.
A fixed dictionary of constants can stand at the top of a rule or in
`words.py`. Each lookup scans entries in order. Move a repeated lookup
outside a loop when the key stays the same.

Each call builds the tables it uses, even when all entries are constants.
Calling a helper 1,100 times with a 1,000-entry table inside it can exhaust
the memory budget. Build the table once before the loop and pass it to
the helper as a `Mapping`, or pass just the entry it needs.

A dict that the rule fills scans its entries on each read and write too.
Ten thousand counts took 0.3 ms with 10 keys, 1.5 ms with 100 and 12 ms with
1,000 on one machine. With the usual budget a rule stops at about 10,000
different keys. Counting neighbours or links stays far below that.
