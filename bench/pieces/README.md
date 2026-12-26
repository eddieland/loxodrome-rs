# When to cut

[The design](design.md) explains why each job needs evidence. [The host guide](../../docs/wiki/Hosts.md#checked-pieces) shows what to send to a worker.

## Repeat the measurements

From the root on Linux, after `make whole`, run the following. Each process prints milliseconds, peak resident KiB, rows sent (including copies), milliseconds through planning and the digest of the report. Compare the last field for each pair.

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

`make lint whole` compares the native and page hosts on invented data and compiled rules in all three languages. `make test-piece-controls` takes out one safeguard at a time in a temporary copy. It requires the named test to fail, then restores the code. A compiler error does not count.
