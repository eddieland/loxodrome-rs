# Roadmap

The order below is an assumption for readers deciding what to inspect first. Each entry describes behavior in the current code.

## Solid today

- **Agreement on completed judgements.** The same compiled rule runs in a page and in the native host. Both compare their reports with Python in tests. The playground comparison includes a finding and a gap, so losing either breaks the test. Start with [test_the_small_map](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py), then compare [wasm.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/wasm.mjs) and [native.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/native.mjs).
- **Measurements between drawn points.** Sampling only vertices misses a crossing. The engine follows the gap along the walk. Start with “They cross between drawn places” in [post_passage](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_passage.py).

## Recently tested

- **Checked pieces.** A worker can say which evidence it lacks. That prevents a lost row from becoming a pass. Start with `a_source_gap_survives_a_lost_worker` in [piece_search.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/piece_search.rs).
- **Nearest points across the date line.** Points on opposite sides can be neighbours. The distance library now searches in space and checks surface distances. Start with `first_candidate_wins_even_across_the_date_line` in [surface.rs](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/surface.rs).

## Current limits, in assumed order of importance

1. **Native fuel is shared within each piece.** In the five-job test, the whole run stops and five separate pieces return five findings. The page has no corresponding host fuel counter. See `collect_the_native_budget_counterexample` in [piece_search.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/piece_search.rs) and the page adapter in [rules.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/page/rules.mjs).
2. **The row budget is per job.** Each job can require its own copy of the same rows. Planning, copying and joining can outweigh the work saved. The public benchmark uses invented maps and includes examples where the whole run is faster and where four workers finish sooner. See [the planner](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge/pieces.rs) and [the benchmark](https://github.com/eddieland/loxodrome-rs/blob/main/bench/pieces/README.md).
3. **Gap profiles measure on a plane.** The profile value and a new distance between its displayed places can differ. [[Along a line]] reproduces the difference.
4. **A map needs a place on Earth.** A schema or map with a flat frame is refused. See `{ flat = "park.shed" }` in [park_lines.rs](https://github.com/eddieland/loxodrome-rs/blob/main/schema/tests/park_lines.rs) and `test_an_edit_must_name_the_frame_and_is_atomic` in [test_geometry.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_geometry.py). The [plan for flat maps](https://github.com/eddieland/loxodrome-rs/blob/main/docs/flat-maps.md) has the order of work.
