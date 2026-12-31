# Opening a map and finding the nearest place

See [sixty rules on a country-sized park](full-size.md) for whole-map native measurements.

See [the cost of row recovery](bad-rows.md) for paired opening times and report bytes.

See [what a set of rules asks twice](../docs/study-set-statistics.md) for the invented campsite in `camp/` and the map from `posts.py`.

See [the results comparison](results.md) for the JSON benchmark in all three hosts, author trials and merge notes.

Run `make bench` at the root. [Profiling](../docs/wiki/Profiling.md) describes the maps, the clocks and the answer checks. Use the generated map for a line profile of a rule in any of the three languages.

```sh
make profile rule=tests/park/rules/slide_gap.py map=target/bench/large.json
```

For Python tables, [compare rows through JSON and direct column loading](tables.md).
For [kept runs](../docs/keep.md), compare [Arrow IPC and compressed JSON](keep.md) after loading.

For a value all along a stream, [compare one question and five with the loop over drawn places](along/README.md).

For a native stack profile on Linux with gperftools installed, run the same executable on the files left by the benchmark. This example uses Bash.

```bash
CPUPROFILE=target/bench/maps.prof CPUPROFILE_FREQUENCY=2000 LD_PRELOAD=libprofiler.so \
  target/release/examples/maps 10 target/bench/{slide_gap,post_clear,chute_steep,post_near,net_tested,pit_size}.wasm
google-pprof --text --cum target/release/examples/maps target/bench/maps.prof
```

For the page, keep function names and collect a Node CPU profile. In the call tree, look below `openMap`, `report` and `ask`. Generating maps and comparing the answers are also in this trace. Use an ordinary build for timings.

```sh
CARGO_PROFILE_SMALL_STRIP=false make bench-build
node --cpu-prof --cpu-prof-interval=200 --cpu-prof-dir=target/bench bench/run.mjs
```

## What took the time

On the original engine the large map gave 4,266 findings and 218 gaps. Judging all six rules took longer than opening in both hosts. This mix deliberately includes a rule that asks from every position of one line about a second line. It is a poor predictor for a map with only points.

* The rule profiler charged 97% of `slide.gap` to `frame.nearest(place)`. It recorded about 72 calls per slide with no repeated arguments. Doubling the number of positions took 3.9 times as long. The line and plane repeat even when the question changes.
* In native CPU samples, 1,070 of 1,296 stacks in `report_open` passed through `measure::nearest`. In a separate V8 profile of judging the large map, 88% passed through that function. The 128-bit multiply and integer conversion helpers alone took 24% of the samples in V8.
* In separate loops opening the large map, JSON deserialization took 40% of native samples and 41% of WebAssembly samples. Dropping the JSON tree took another 14% natively. Most numbers in these maps are coordinates. Their type is already known.
* With the search improved, 143 of 679 native report samples were in `judge_said` and 96 in the host's `Sums::said`. Both passed whole lists of JSON values back through the serializer.

## Results by change

These measurements used Linux x86-64 (AMD EPYC 9V74, a quota of four CPUs), Rust 1.103.0-nightly (7e1da703d) and Node 24.22.3. `CARGO_PROFILE_RELEASE_LTO=false make bench` kept the cost of rebuilding the native host down for all comparisons. The page used the usual `small` build with fat LTO. Both hosts used the same six rule modules.

Each step below includes the preceding ones. The times are in milliseconds for 6,144 things, median ± median absolute deviation, seed 42. Two passes in opposite order gave 22 samples per step, each batch after three warmups. Code costs count net lines of production Rust, without tests or documentation.

| Step | Expected saving | Native | WebAssembly | Cost |
| --- | --- | ---: | ---: | --- |
| Search long lines | Project once and skip distant groups of eight edges | 623 ± 58 → 139 ± 9 | 1254 ± 78 → 182 ± 14 | +87 lines and one projected line per open map |
| Read typed coordinates | Avoid allocating and dropping a JSON array for each position | 80.1 ± 6.9 → 32.2 ± 1.8 | 68.8 ± 3.9 → 45.0 ± 5.7 | +74 lines, including a second read on malformed input |
| Move report arrays | Avoid copying findings once in the engine and again in the native host | 143 ± 11 → 112 ± 8 | 172 ± 15 → 169 ± 9 | +6 lines |

The first and third rows time judging. The middle row times opening. Each cell compares the step with the previous build. Moving the arrays saved 31 ms in the native host. In WebAssembly the 3 ms change was smaller than the variation between runs.

After these changes, `measure::nearest` still accounted for 39% of native judgement samples and 38% in WebAssembly. The two native functions assembling reports fell from 35% of judgement samples after the first change to 7%. The line profiler estimated 2.1 times as long for twice as many positions. Its deterministic cost counts were unchanged. The page engine grew by about 13 KiB.

## What stayed out

Rebuilding links in `Map::connect` accounted for 92% of native edit samples and 84% in WebAssembly. A prototype that kept reverse links when their inputs were unchanged saved about 0.3 ms per edit in a loop moving one post. It needed another way to apply rows and track when links were valid. Moving the findings saved more time per map with much less code.

Every host uses the same JSON reader. Parallel rules would leave the single expensive rule on one core. Next, measure winding lines and lines that double back before trying another level of boxes. Each search still visits all the boxes of one line.

An independent comparison against `5a86cb2` covered 256 random maps and 1,536 edits, including 317 refusals. The old and new engines agreed on 724,449 nearest places including the bits of the fraction, 1,792 page reports and 6,232 JSON edge cases. A separate check compared 512 reports from the native host with the page. They all matched.
