# Searching a partly drawn table

Each of 10,000 posts counts benches within one metre. All 10,000
drawn benches lie outside the radius. Add unlocated benches to the same
table. A zero count can prove clearance only in the first row.

| Extra unlocated benches | Main (ms) | Branch (ms) | Main passes | Branch passes | Branch gaps |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 11.63 | 11.56 | 10,000 | 10,000 | 0 |
| 1 | 10.86 | 23.73 | 10,000 | 0 | 10,000 |
| 10,000 | 11.71 | 23.50 | 10,000 | 0 | 10,000 |

The spatial index keeps one unlocated id per table. Each incomplete
judgement reports a single gap, so reporting grows with the number of
posts. The complete-map difference is smaller than the variation across
runs. These numbers cover the native engine, including collecting and
sorting the report with passes enabled. They exclude loading, building
the index, compiling guests, WebAssembly calls and browser rendering.

Run the [test](../engine/src/judge_tests/search_cost.rs) from the root.

```sh
cargo test --release --locked -p loxodrome-engine --lib optional_search_cost -- --ignored --nocapture
```

For the baseline, copy the same test file into a checkout at
`954d37f` and append `mod search_cost;` to `engine/src/judge_tests.rs`.
The separate `incomplete_search` test fails there with a recorded pass.
The branch engine was built at `2c1d74d`. Each process warms up once
and prints the median of eleven runs per map. The table gives the median
of ten process medians on one logical CPU of an AMD EPYC 9V74, reversing
the order of the two binaries on each round.
