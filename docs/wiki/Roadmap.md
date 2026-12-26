# Roadmap

This is a reading of the code, tests and design notes. **Priorities are assumed.** There are no commitments or dates.

## Solid today

- **Agreement on completed judgements.** The same compiled rule runs in a page and in the native host. Both compare their reports with Python in tests. The playground comparison includes a finding and a gap, so losing either breaks the test. Start with [test_the_small_map](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py), then compare [wasm.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/wasm.mjs) and [native.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/native.mjs).
- **Measurements between drawn points.** Sampling only vertices misses a crossing. The engine follows the gap along the walk. Start with “They cross between drawn places” in [post_passage](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_passage.py).

## Where work is happening

These two changes have landed on main. They suggest areas of focus. The repository gives no assignment for the next change.

- **Checked pieces.** A worker can say which evidence it lacks. That prevents a lost row from becoming a pass. Start with `a_source_gap_survives_a_lost_worker` in [piece_search.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/piece_search.rs).
- **Nearest points across the date line.** Points on opposite sides can be neighbours. The distance library now searches in space and checks surface distances. Start with `first_candidate_wins_even_across_the_date_line` in [surface.rs](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/surface.rs).

## Likely next, in assumed order

1. **Make native step limits agree across cuts.** In the five-job test, the whole run stops. Five pieces return five findings. Run the map whole when the shared limit matters. Start with `collect_the_native_budget_counterexample` in [piece_search.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/piece_search.rs). Try recording charges in original call order before releasing findings.
2. **Bound planning and delivery size.** A row limit per job still lets many jobs copy the same long list. Start by counting bytes and repeated ids in [the planner](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge/pieces.rs). The [review](https://github.com/eddieland/loxodrome-rs/blob/main/bench/pieces/review.md#what-needs-a-design) suggests sharing lists.
3. **Help a host decide when to cut.** Planning alone can cost more than a whole run. Compare cheap point searches with repeated walks in [the benchmark](https://github.com/eddieland/loxodrome-rs/blob/main/bench/pieces/README.md). Include copies and joining in the estimate.

## Questions still open

- **Can different hosts share enough evidence to enforce one fuel limit?** The page has no host step counter. The native host charges for instructions and engine calls. Start by tracing one call through [running.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/running.rs) and [rules.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/page/rules.mjs). Identify what the page cannot report.
- **How close is a gap on the plane to one on the ellipsoid?** Grid rounding explains only part of the error. On a long stretch right at the limit, a small error can change the fraction below it from zero to one. Start with the [walk tests](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_along.py) and separate projection error from rounding a displayed place.

## Outside the design

- **No park vocabulary in the engine.** That would tie every schema to one map. Start a shared measurement beside [sand](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/measures/lib.rs) and declare it in [the schema](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml).
- **No guessing a pass from missing evidence.** A missing row can hide the only fault. Add a case to [damaged_pieces_never_erase_a_job](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge/pieces/tests.rs) and check the reason and missing ids.
