# Repeat the park experiment

Use a trusted checkout with the tag commit available, the [usual
tools](../../CONTRIBUTING.md), Python 3.11+ for the count and a local
Playwright installation for the optional Chromium run. From the root run

```sh
uv sync --locked
make measures types
cargo build --locked --lib --profile small --target wasm32-unknown-unknown -p loxodrome-engine
python3 docs/settings-inside/count.py
.venv/bin/lox check tests/park
.venv/bin/pytest -q tests/test_settings_inside.py
CHROMIUM=/usr/bin/chromium node docs/settings-inside/compare.mjs
.venv/bin/python docs/settings-inside/watch.py
for rule in post_fills.ts post_counts.ts post_keeps.rs frame_posts.ts frame_posts.rs
do
  make module rule=tests/park/rules/$rule
done
```

Set `CHROMIUM` to your executable or omit it for Node running the same
page host. Browser requests stay inside Playwright. The comparison leaves
a fresh directory under `target/` with the moved Python sources, both
builds and the layout. It extracts all Python rules and their settings
from 9811564, with the same park measurements for both builds. It checks
the preview, migration, second preview, actual bytes, and whole reports
including repeated keys, trial results, passes, stops, gaps and build
digests. The native call is the Rust host through `core.judge_files`.
The page calls `judge` in `page/index.mjs`. Neither receives source paths
as build metadata. The source hashes necessarily change. The three
foreign fixtures test deliberately bad behaviour. The last two builds
test ordinary shared settings.

For an independent tag baseline, also build the Python extension
in a separate 9811564 worktree. Copy the original Python-only park
into a fresh folder there (retain `tests/park` relative to it and copy
the measurement Wasm). Compile there with that worktree's
`.venv/bin/lox compile tests/park --out before`. Set `BASELINE` to the
absolute path of that output when running the comparison. The recorded
run used an archived tag package with its original native extension
on `PYTHONPATH` and the same input paths. Run the watch script with
the tag Python and package for the old timing. It detects the old API
and only measures the file.

The watch script changes one frame on a copy of results.json and gives
post.clear a local value instead of its schema reference. Both choices
satisfy the drawings. The post is about 1106 mm from that frame, so
changing 1050 to 1200 must add a finding. Each process warms once.
The timer splits at the return from `fill_settings`. The second stage
includes rechecking drawings and assembling the native report. The
last measurement includes the write, 40 ms polling, quiet interval,
diff and reading the JSON line. No cold start or file watcher restart
is included.
