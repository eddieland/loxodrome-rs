# Keeping a loaded park

**Arrow does not win.** Both encodings preserved all the evidence in this
experiment. Arrow was smaller and wrote faster at scale. Reading it would
require PyArrow in the base wheel or a new IPC and compression reader in
the engine. Keep compressed JSON rows. Python already has JSON and zlib,
the native host already understands JSON, and a browser can inflate zlib
with DecompressionStream("deflate"). Keep Arrow as an optional export.

## What the clock counts

[Two prototypes](keep.py) start with the same materialized rows in engine
units. Write includes conversion and closing the files. Open includes
reading, decompression and materializing every row, including the Arrow
validity and presence checks. No fsync or cache flush. Creating the park,
checking equality, rebuilding spatial indexes, compiling rules and judging
are outside both clocks. These are codec measurements before implementation,
not timings for a whole run.

| Things | Encoding | Bytes | Write (s) | Open (s) |
| ---: | --- | ---: | ---: | ---: |
| 1,000 | Arrow IPC, Zstd | 15,583 | 0.0025 | 0.0013 |
| 1,000 | JSON, zlib 6 | 17,666 | 0.0025 | 0.0014 |
| 100,000 | Arrow IPC, Zstd | 1,033,575 | 0.1486 | 0.1336 |
| 100,000 | JSON, zlib 6 | 1,715,581 | 0.2970 | 0.1927 |
| 1,000,000 | Arrow IPC, Zstd | 8,682,279 | 1.4335 | 2.7287 |
| 1,000,000 | JSON, zlib 6 | 17,225,951 | 3.2652 | 2.5889 |

## What survived

Each invented chute has two vertices. The grid and successive ids compress
well. Both readers reproduced every row and the header at all three sizes.

| Evidence | JSON | Arrow IPC, one file per supplied kind |
| --- | --- | --- |
| Nanodegrees and micrometres, zero and missing height | Integer triples with null | List of fixed triples of nullable int64 |
| Prefix, source kind, text or integer id including 26 digits | Table name, map id, prefix length and integer flag | Same, with a string id column |
| Unknown and explicit none in one column | Omit key or write null | An extra presence bit alongside validity |
| Absent column, absent table, supplied empty table | No field, no key, empty list | No field, no file, file with schema and zero rows |
| Shell, kind override, incoming bound | Header | Same JSON header counted in bytes |
| Rejected slide, source, repeated written links, finding and row | Header | Same header |

Plain Arrow nulls alone lose a distinction. A file of ordinary rows alone
also loses evidence for rejected things. Neither trial ever used double
coordinates, WKB, PROJ or the database.

Linux x86-64, four CPU quota, 16 GiB, CPython 3.12.14, PyArrow 27.0.0.
Medians of three fresh processes per case, on a shared build machine.
Small timings in particular vary with scheduling. Run with the Arrow extra.

```sh
for methods in "arrow json" "json arrow" "arrow json"; do
  for n in 1000 100000 1000000; do
    for m in $methods; do python -m bench.keep "$n" "$m"; done
  done
done
```

## Check with the finished package

These first timings cover a complete judgement before batching. Each
invented chute has two WKB vertices and a prefixed integer id. Every
`chute.steep` comparison passes. Keep includes compilation, sandboxed
judgement, recording every passing key and writing the file. Replay opens
the file, rebuilds the map, judges and compares the reports. I also checked
the returned reports for equality after the clock stopped.

| Things | File bytes | Keep (s) | Replay (s) | Peak process RSS (KiB) |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 61,737 | 0.131 | 0.125 | 89,888 |
| 100,000 | 2,329,294 | 0.801 | 0.711 | 360,396 |
| 1,000,000 | 22,966,878 | 6.802 | 7.303 | 2,704,180 |

Medians of three fresh processes on the same shared machine during other
builds. The initial table import is outside both clocks.

The original 2.58 GiB peak came during replay. The expanded map took 146 MiB
of JSON text. The reader also held a million parsed rows with nested arrays
of vertices while rebuilding the engine columns and id index. Process RSS
includes the table import and the first report with a million passing keys
kept for comparison. Writing one row at a time and restoring batches of 8,192
from the same text brought the median peak down to 1.29 GiB (1,353,460 KiB)
in three fresh runs. Keep took 5.168 s and replay 6.057 s. The 22,966,878
bytes matched exactly. In a separate process, replay alone fell from 2.31
to 0.73 GiB.

To repeat with a release build of the wheel and the Arrow extra, run from
the checkout.

```sh
make measures
for trial in 1 2 3; do
  for n in 1000 100000 1000000; do python -m bench.keep "$n" whole; done
done
```
