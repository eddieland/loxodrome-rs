# When to cut

[The design](design.md) explains why each job needs evidence. [The host guide](../../docs/wiki/Hosts.md#checked-pieces) shows what to send to a worker.

**Keep the point search whole**, even at a million rows on this machine. The planner alone took longer than the entire whole-map run. Measuring the narrowest gap between two sides also stayed faster whole through 49,152 rows.

**Try cutting for repeated, expensive comparisons.** With eight sides per post the first faster median came at 1,008 rows. The difference was small and the runs overlapped. At 1,728 rows all five cut runs beat all five whole runs. At 9,216 rows four workers nearly halved the time and used 3.7 times the memory. The number of busy bands and the work per job matter. There is no universal row threshold.

## Measured cost

Linux with a quota of four CPUs and 16 GiB. Medians of five fresh processes per mode, alternating which ran first. The largest case for each rule used three. Plan time is included in cut time. Every pair had matching report digests. The tables give total rows including the posts.

| Rule | Rows | Whole ms | Cut ms | Plan ms | Whole MiB | Cut MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `post.clear` | 1,000 | 10.1 | 28.8 | 11 | 11.9 | 16.6 |
| `post.clear` | 10,000 | 29.0 | 88.6 | 43 | 17.8 | 38.1 |
| `post.clear` | 100,000 | 241.5 | 956.9 | 498 | 74.5 | 235.8 |
| `post.clear` | 1,000,000 | 4,424.2 | 15,325.3 | 8,397 | 699.1 | 2,143.4 |
| `post.passage` | 3,072 | 83.2 | 165.0 | 113 | 31.1 | 87.3 |
| `post.passage` | 12,288 | 243.4 | 679.2 | 473 | 91.4 | 313.1 |
| `post.passage` | 49,152 | 1,325.2 | 2,652.9 | 1,962 | 332.2 | 1,203.6 |
| `slide.gap` | 144 | 54.4 | 72.9 | 11 | 12.4 | 19.4 |
| `slide.gap` | 288 | 106.6 | 137.4 | 15 | 13.6 | 28.2 |
| `slide.gap` | 432 | 148.7 | 195.8 | 21 | 14.8 | 37.1 |
| `slide.gap` | 576 | 220.7 | 264.8 | 31 | 15.8 | 45.1 |
| `slide.gap` | 720 | 253.6 | 268.7 | 35 | 17.1 | 52.6 |
| `slide.gap` | 864 | 313.3 | 314.0 | 36 | 18.0 | 60.7 |
| `slide.gap` | 1,008 | 380.7 | 368.5 | 66 | 19.0 | 68.0 |
| `slide.gap` | 1,152 | 388.9 | 354.9 | 57 | 20.2 | 76.6 |
| `slide.gap` | 1,728 | 701.6 | 429.0 | 144 | 24.4 | 107.9 |
| `slide.gap` | 2,304 | 817.8 | 467.4 | 139 | 30.5 | 140.5 |
| `slide.gap` | 9,216 | 3,644.9 | 1,870.9 | 552 | 89.3 | 331.5 |

These layouts favoured cutting. Each row travelled exactly once. The point searches rarely found another post, and the linked sides stayed in their post's band. A chain crossing many bands copies rows and can need quadratic space for per-job lists. The source still holds the snapshot, and a worker with too little evidence gives no verdict. Rebuild after an edit. This version has no incremental reuse or scheduling service.

## Repeat the measurements

From the root on Linux, after `make whole`, run the following. Each process prints milliseconds, peak resident KiB, rows sent (including copies), milliseconds through planning and the digest of the report. Compare the last field for each pair.
Set `PIECE_TIMES=1` to see planning, worker and join times separately on standard error.

```sh
export CARGO_PROFILE_RELEASE_LTO=false
make bench-build
cargo build --locked --release -p loxodrome-host --example pieces
for workers in 0 4; do
  target/release/examples/pieces 1000000 0 "$workers"
  target/release/examples/pieces 16384 64 "$workers"
  target/release/examples/pieces 1024 64 "$workers" bench/slide_gap 8
done
```

The arguments are posts, positions on each side and workers. Zero workers runs the ordinary native host. Zero positions uses a point search. Otherwise each post carries two sides for `post.passage`. The last command gives each post eight sides. There `slide.gap` finds the nearest place on every other side at each drawn position, following links both ways.

The generator places 1,024 posts per row. The cuts are fixed longitude bands 64 posts wide. At most 16 bands have owners. Four threads take turns by band number. A small map can use just one thread. The source and workers run in one process. Wall time includes reading the snapshot from memory, checking examples, planning, worker startup, judging and joining. It excludes generating the JSON, final report encoding and network traffic. Peak memory is the process high water mark, including the generator and all workers.

## Tests

The original standalone experiment on 200 invented maps compared 63,384 jobs across 1,622 pieces. Bare cuts changed the findings on every map. The checked model agreed on every job. It ran twelve functions beside the engine. The current tests run compiled modules, including a directed walk that silently drops its finding on a bare fragment.

`make lint whole` compares the native and page hosts on invented data and compiled rules in all three languages. `make test-piece-controls` takes out one safeguard at a time in a temporary copy. It requires the named test to fail, then restores the code. A compiler error does not count.

## Whole maps before and after

At `43cd174` and again with the piece hosts, I ran `SEED=n RUNS=5 node bench/run.mjs` for n from 1 through 30 after `make bench-build` with release LTO disabled. Each seed gets three warmups. All 90 native report files, including the changes and the reports after edits, matched byte for byte with `cmp`. The driver also compared the page results with native. The ordinary page engine grew by 754 bytes. Loading the piece calls is optional.

Median judge time in milliseconds across the 30 seed medians. The interval uses the 10th and 21st ordered differences on matched seeds, a roughly 96% interval for the median difference assuming independent samples.

| Host | Rows | Main | With change | Paired difference interval, ms |
| --- | ---: | ---: | ---: | ---: |
| Native | 96 | 1.397 | 1.360 | −0.101 to +0.023 |
| Native | 768 | 9.494 | 9.328 | −0.453 to +0.174 |
| Native | 6,144 | 75.694 | 75.935 | −1.138 to +1.829 |
| Page | 96 | 2.669 | 2.783 | −0.112 to +0.343 |
| Page | 768 | 14.282 | 14.307 | −0.357 to +0.220 |
| Page | 6,144 | 109.489 | 110.084 | −4.783 to +5.574 |

Every interval contains zero. This test could miss small slowdowns, especially for short page runs. The two builds ran at different times on a shared machine. Only the piece hosts inspect imports for planning, watch link calls and collect reads for each job.
