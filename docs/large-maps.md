# A nightly run on one machine

These are starting points for [one invented park with sixty rules](../bench/full-size.md).
Allow more for longer lines, wider searches, larger networks and many
findings. The machine suggestions include room for the OS and temporary
work. They are estimates. All measurements used four CPUs and 16 GiB.

| Things | Suggested cores / RAM | Measured wall / peak, packed |
| ---: | ---: | ---: |
| 100,000 | 2 / 2 GiB | 0.68 s / 65 MiB |
| 1,000,000 | 2 / 4 GiB | 6.27 s / 431 MiB |
| 5,000,000 | 4 / 8 GiB | 24.53 s / 2.01 GiB |
| 10,000,000 | 4 / 16 GiB | 46.62 s / 3.90 GiB |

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

## When the map is larger than the memory

In memory a map takes up to two and a half times the size of its file. If the
kernel kills a run for want of memory, ask it to page on 64-bit Linux:

```sh
LOX_PAGING=always lox judge . --map map.json --spill /var/tmp --json
```

The columns of the map then lie in scratch files, and the kernel moves pages
in and out as the rules read them. The report is the same. `--spill` does this
for findings, gaps and passes. Leave it out if there are few of them. Without
it each worker of `--jobs` keeps its answers in memory.

* Nothing pages without `LOX_PAGING=always`, so other runs need no disk.
* The files go to the `--spill` folder, else to `TMPDIR` or `/tmp`, else to
  `/var/tmp`. It must be on ext4 or XFS and have four times the size of the map
  free. Other file systems, such as Btrfs, tmpfs or the overlay of a
  container, cannot promise that a page still fits on a full disk. Mount a
  volume there.
* If no folder will do, or it fills up, the rest stays in memory. A line on
  stderr that starts with `note:` says so. With `--timings` it is a JSON line
  with the stage `note`.
* The files have no names and vanish with the process, even a killed one. In
  a Python process that goes on, a few MiB can stay for the next run.
* It takes longer: 13.0 s instead of 8.9 s for one million rows in 120 MiB on a
  fast local disk. A slow disk, or rules that jump across the map, can take
  much longer.
* Rows with defects, a `covers` window and `units` after the tables need no more
  memory than a sound map. An id on two rows makes the reader start again, and
  so do late `units`. What still takes many times the size of the file is a
  map that is refused as a whole, such as a file that was cut off, or one with
  a `removed` list. If most rows have a defect or a gap, their findings and
  gaps can need more than the map. Use `--spill` for these.
* `--keep`, `--text` output, `lox watch` and a map opened in Python or in a
  page keep what they hold in memory.

### Measured with less memory

A cgroup limits the memory of the whole process, including its file pages, and
the kernel kills what cannot stay below. One million rows as JSON (266 MiB),
sixty rules, `--jobs 4` where the table does not say otherwise.

| Limit MiB | `LOX_PAGING` | Passes | `--spill` | Wall s | Peak MiB | Scratch MiB |
| ---: | --- | --- | --- | ---: | ---: | ---: |
| none | | no | no | 8.9 | 646 | 0 |
| 400 | | no | no | killed | 400 | 0 |
| 400 | `always` | no | no | 10.6 | 400 | 808 |
| 200 | `always` | no | no | 11.8 | 200 | 804 |
| 120 | `always` | no | no | 13.0 | 120 | 804 |
| none | | yes | no | 9.1 | 1,259 | 0 |
| 400 | `always` | yes | no | killed | 400 | 804 |
| 400, one job | `always` | yes | no | 17.1 | 400 | not measured |
| 200 | `always` | yes | yes | 16.4 | 200 | 804 |

Reports with the same options had the same bytes. Scratch counts the files of
the map only. One sample each on a fast virtual disk. An earlier prototype
judged ten million rows as JSON in 1 GiB in 101 s, against 97 s and 6,183 MiB
in memory, also with the same bytes. It wrote the answers with `--spill` in
both runs. A slower disk has not been measured.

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

## Judge a map in pieces

A host with one snapshot can send work to several workers. Each job gets findings, a pass, or a reason for no verdict and the ids of any missing rows. A worker that lost the far end of a linked line cannot pass it. Rule files stay the same.

In the [three-tree project](../loxodrome/README.md#rules-on-a-map-of-your-own),
compile the rule with `uv run lox compile rules/tree_load.py`. Save this
as `pieces.py` and run `uv run python pieces.py`.

```python
from pathlib import Path

from loxodrome.rules.pieces import Pieces

built = Path("target/try")
layout_text = (built / "schema.json").read_text()
module_bytes = [(built / "tree_load.wasm").read_bytes()]
map_text = Path("data/rows.json").read_text()
host = Pieces(layout_text, module_bytes)
cut = host.cut(map_text, [[5000], [0]])
plan = cut["plan"]
replies = [host.work(piece, rows) for piece, rows in zip(plan["pieces"], cut["rows"])]
result = host.join(plan, replies)
print(result["jobs"], result["report"])
```

For a gate drawn only by its posts, the host can pass `owners={"gate7": [1, 0]}` to `cut` to give its jobs to another piece. Other jobs follow their first drawn position or default to (0, 0) without one.

Keep the plan at the source. Each call of `work` can run elsewhere with the same modules and settings. Read `result["jobs"]` as well as `result["report"]`. Run whole when the native host's map-wide fuel limit matters. [Host calls in Rust, Python and TypeScript](wiki/Hosts.md#checked-pieces) · [What is checked](../contract.md#checked-pieces) · [When cutting pays](../bench/pieces/README.md).
