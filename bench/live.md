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

## Painted frames

The machine ran Linux 6.18.64 on an EPYC 9V74 with a four-CPU quota and
16 GiB. Revision `b8f4ad5` used Python 3.12.14, Node 24.22.3, Rust
nightly-2026-12-26 and Chromium 156.0.8078.79. The native extension
was built without LTO. Rust rules kept the usual optimized profile.
Other builds finished before measurement. Each size starts a separate
watch. Times are in milliseconds, **median / nearest-rank p95**.

| Rule | Rows | Saves | Changed list | List and detail |
| --- | ---: | ---: | ---: | ---: |
| Python | 32 | 101 | 103.3 / 161.0 | 152.3 / 213.2 |
| Python | 100,000 | 101 | 281.5 / 427.6 | 328.4 / 477.6 |
| TypeScript | 32 | 21 | 292.0 / 574.8 | 342.0 / 608.2 |
| TypeScript | 100,000 | 21 | 475.7 / 805.0 | 492.4 / 888.4 |
| Rust | 32 | 21 | 10,008.2 / 11,562.5 | 10,357.2 / 11,962.4 |
| Rust | 100,000 | 21 | 10,365.0 / 13,485.9 | 11,082.2 / 14,285.9 |

On 32 rows the Python list arrived within 300 ms on 100 of 101 saves.
The complete view met that time on 97. On 100,000 rows it was 68 and 14
respectively. The second clock includes checking both sides of the selected
decision. Rust also replays the earlier calls in order, because a guest can
keep state. For the short walkthrough start with Python.

## Terminal without the page

Two sets of 101 saves per size and revision used the
[plain terminal workload](instant_terminal.py). The order of revisions was
reversed in the second set. Each reply had to match the expected complete
message. All 404 changed replies matched across revisions, as did the first
answers. Here are the combined times in milliseconds, median / p95.

| Rows | Saves per revision | instant-save | live |
| ---: | ---: | ---: | ---: |
| 32 | 202 | 79.1 / 130.2 | 84.4 / 205.5 |
| 100,000 | 202 | 262.0 / 478.3 | 266.3 / 424.6 |

All 24 [JSON comparisons](#check-ordinary-watch-against-instant-save) matched.
The terminal runs varied, especially at the tail. Only `--page` uses the
page server, decision build and replay.

For a closer [paired comparison](live_terminal.py), keep both watchers open.
Give the path to a second trusted checkout prepared as below. Save on one
side, read its complete reply and immediately save on the other side.
Change which revision goes first every two saves to cover both directions.

```sh
.venv/bin/python bench/live_terminal.py ../instant-save > target/paired.jsonl
.venv/bin/python bench/instant.py --table < target/paired.jsonl
```

All 402 paired replies matched byte for byte. Median and p95 were close
in this run. The difference between runs was larger than the difference
between watchers. These measurements cannot establish an identical cost
on every machine.

| Rows | Pairs | instant-save ms | live ms |
| ---: | ---: | ---: | ---: |
| 32 | 201 | 74.30 / 94.46 | 72.66 / 93.28 |
| 100,000 | 201 | 275.49 / 369.50 | 271.31 / 345.68 |

## Check ordinary watch against instant-save

Prepare separate trusted checkouts with the same toolchain, locked packages
and park measurements. Run the following from each root. Keep the first
output as `before.jsonl` and the second as `after.jsonl` in one directory.

```sh
.venv/bin/python bench/instant.py --languages py,ts,rs --turns 3 --edits 0 --no-rss > target/replies.jsonl
```

In that directory compare the [driver's](instant.py) hash of the exact
verdict bytes and the one field it removes, the call count. Include the
initial reply. A moved Rust library line can change the module digest in
an otherwise identical report. This check catches that regression.

```sh
python - <<'PY'
import json

def answers(path):
    with open(path) as stream:
        for line in stream:
            row = json.loads(line)
            yield tuple(row[k] for k in ("language", "rows", "event", "calls", "sha256"))

before = list(answers("before.jsonl"))
after = list(answers("after.jsonl"))
assert len(before) == len(after) == 24
for old, new in zip(before, after):
    assert old == new, (old, new)
PY
```
