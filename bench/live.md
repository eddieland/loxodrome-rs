# From a saved rule to a painted answer

Use a trusted checkout on Linux. Follow [the build instructions](../CONTRIBUTING.md#build-and-test).
Put Chromium on PATH. The [driver](live.py) uses Playwright and Pillow in a
separate Python environment. Only the driver needs those two packages.

```sh
export CARGO_PROFILE_RELEASE_LTO=false CARGO_BUILD_JOBS=4
uv sync --locked
npm ci --no-audit --no-fund
make measures
uv venv target/frames
uv pip install --python target/frames/bin/python playwright==1.62.0 pillow==13.0.0
target/frames/bin/python bench/live.py --languages py --turns 101 > target/live.jsonl
target/frames/bin/python bench/live.py --languages ts,rs --turns 21 >> target/live.jsonl
target/frames/bin/python bench/live.py --table < target/live.jsonl
```

For each language and size, the driver runs the checkout's installed
`lox watch tests/park/rules/post_clear.EXT --page` in a temporary copy.
It sends the private address to headless Chromium and suppresses the second
browser launch. The page runs at 1440 × 900, scale 1, in light mode.

The inputs and saves come from the [terminal benchmark](instant.md).
Every save uses a new literal on a different side of the distance between
P0 and P1. The same two keys appear and disappear. The 100,000 rows are
50,000 posts and 50,000 slides. The initial build and load finish before
the first save. Keep every edit, including the restart of the TypeScript
checker after loading the larger map.

Start the clock at the atomic rename. Use Chromium's
`Page.screencastFrame` monotonic timestamps on the same Linux clock.
Check each captured PNG against the corresponding rectangles in a settled
screenshot. The first matching list gives the **verdict** time. The first
frame matching the list, both marked lines, both readings with their limits
and the drawing gives the **detail** time. Check the keys, change direction
and exact old and new literals in the page too. A missing frame or a
rectangle outside the viewport fails the run.

This measures the browser compositor. A physical display can add latency.
Capture itself takes work and can miss an intermediate frame. PNG delivery
and the checks may finish well after its timestamp.
