# A nightly run on one machine

These are starting points for [one invented park with sixty rules](../bench/full-size.md).
Allow more for longer lines, wider searches, larger networks and many
findings. The machine suggestions include room for the OS and temporary
work. They are estimates. All measurements used four CPUs and 16 GiB.

| Things | Suggested cores / RAM | Measured wall / peak, packed |
| ---: | ---: | ---: |
| 100,000 | 2 / 2 GiB | 1.31 s / 73 MiB |
| 1,000,000 | 2 / 4 GiB | 5.72 s / 543 MiB |
| 5,000,000 | 4 / 8 GiB | 32.97 s / 2.55 GiB |
| 10,000,000 | 4 / 16 GiB | 56.92 s / 5.04 GiB |

## Each night

Build the native host with `cargo build --locked --release -p loxodrome-host`.
Compile rules and measurements against the same schema. Feed a complete
[packed snapshot](tables.md#packed-snapshots-for-the-native-judge) directly
from the exporter, or omit `--packed` for a CRS84 JSON file. For JSON put
`units` before the tables. Recovery and survey windows can need much more
RAM. Run in a new directory per night so an incomplete report can never
replace a good one. This shell example assumes the checkout and inputs in `in/`.

```sh
set -eu
out=$(mktemp -d nightly.XXXXXXXX)
status=0
target/release/lox-judge --packed --jobs 4 --timings --spill "$out" \
  in/schema.json in/map.lox in/modules/*.wasm \
  >"$out/report.tmp" 2>"$out/times.jsonl" || status=$?
case $status in
  0|1|3|4) mv "$out/report.tmp" "$out/report.json" ;;
  *) echo "Incomplete run in $out" >&2; exit "$status" ;;
esac
echo "$out/report.json"
exit "$status"
```

Exit 4 means findings, 1 means an active rule stopped, 3 means the map
was refused and 2 means setup or output failed. Even on 0 check gaps,
absent tables, absent columns and trials. A disappearance alone cannot
prove a repair. Keep the inputs, settings, binaries and report together.
Rejudge the full snapshot after edits. [Selective replay](../bench/full-size.md#second-night)
has only been checked for a limited set of replacements.

## When it takes too long

* Sort the `rule` lines in `times.jsonl` by `wall_s`. Check the calls and
  steps of the slowest rule, then profile its source. Bound the search
  radius and avoid walking a whole network again from every member.
  `--jobs auto` uses available CPUs. One rule stays on one worker.
* Set `--rule-steps ID=N` using the measured steps and room for growth.
  A stopped rule loses all its partial answers and leaves a `budget` gap.
  A single engine operation can still take time. Set a job deadline too.
* If writing dominates, omit `--spill` when answers fit in memory.
  Otherwise allow scratch space for two sets of sorted runs plus stdout.
  `--record-passes` can make the report much larger. If loading dominates,
  check the input format and vertex count before adding cores.
