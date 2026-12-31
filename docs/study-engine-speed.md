# Can a large map be judged faster with the same answers?

Three ideas, tried in whole runs against main (`d92cdcc`). **Two help, each on its own kind of map, and with four
workers little of it is left.** No report changed by one byte, once a bug on main was fixed (below).

| Idea | Gain in whole runs, 1 worker / 4 workers | Cost | Risk to answers | Recommendation |
| --- | --- | --- | --- | --- |
| 1 · Project less | Crowded maps 8 to 13 % / 2 %. Sparse maps nothing | 173 lines, memory +0.2 % at most | Low. A box decides only what cannot be near | **Build**, but see the loss below |
| 2 · Judge by place | Rows in random order 4 to 17 % / 4 % to a loss of 5 %, in the noise. Rows already in order nothing. Paged to disk with little memory 31 % | 117 lines, memory the same | Low. A rule that keeps something between things sees another order | **Later**, with paging |
| 3 · Tell the engine the limit | Not built. At best 8 % crowded, 4 % sparse | A new engine word, compiler, explain | Highest of the three | **Drop** |

Seconds of main, then the change in %, each for 1 worker / 4 workers. Medians of 9 interleaved runs (100,000 rows) or
7 (1,000,000), 60 rules.

| Map and order of rows | Main | Idea 1 | Idea 2 | Both |
| --- | ---: | ---: | ---: | ---: |
| Sparse 100,000, by place | 1.42 / 0.96 | −0.5 / −2.4 | +0.3 / −2.3 | +0.1 / −1.7 |
| Sparse 100,000, random | 1.50 / 0.96 | −0.3 / +1.2 | −3.6 / −4.1 | −3.2 / −3.4 |
| Crowded 100,000, by place | 6.17 / 3.59 | −8.4 / −1.7 | +0.1 / −0.5 | −7.6 / −1.6 |
| Crowded 100,000, random | 7.08 / 4.14 | −8.6 / −2.0 | −6.0 / −1.9 | −12.6 / −5.5 |
| Sparse 1,000,000, by place | 11.9 / 7.9 | −0.8 / −3.4 | −2.7 / −1.7 | −1.8 / −6.0 |
| Sparse 1,000,000, random | 17.2 / 9.0 | −5.7 / +3.3 | −17.3 / +2.1 | −15.4 / +0.5 |
| Sparse 1,000,000, worst | 15.5 / 8.3 | −5.1 / +7.0 | −11.2 / +5.0 | −12.7 / +1.0 |
| Crowded 1,000,000, by place | 62.4 / 35.8 | −12.7 / −1.6 | −4.6 / +1.9 | −11.3 / −1.7 |

The machine had 4 virtual processors. Runs with 1,000,000 rows vary by up to 7 %, one by 10 %, so trust no single
difference below that. With four workers, judging is only about a third of the run.

* **The loss.** Idea 1 alone was slower on sparse, unordered maps of 1,000,000 rows with four workers in all 4 series, by
  3 to 7 %. That breaks the limit of 3 %. With one worker the extra time was in one rule, `sign.visible`. The cause is
  not proven. With idea 2 the loss was gone. Find the cause before you build idea 1 alone.
* **WebAssembly**, both ideas, 7 runs: crowded 100,000 −9.7 %, sparse 100,000 −2.6 % (random −6.8 %), sparse 1,000,000
  −1.2 % (random −7.5 %). The crowded map of 1,000,000 rows needs more than the 4 GiB of WebAssembly, on main too.
* **Small maps**, both ideas, 41 runs of about 1,000 rows: native no change, WebAssembly +0.4 % and −3.2 %, but
  there the peak of memory grew by up to 4 MiB (4 %), about as much as it varies. In
  `make bench` native judging takes 5 to 10 % less, and nothing grows by more than 3 %.
* **Recorded passes**, both ideas: crowded 100,000 −7.8 %, sparse −0.6 %.
* **Paging** (pull request 105, 1 worker, 7 runs), sparse 1,000,000: with 120 MiB, random rows took 75 s and not 108 s.
  With 200 MiB −2 %, with 400 MiB −9 %. Rows by place: +0.9 to +1.6 %.

## What was built

**Idea 1.** A line with more than eight positions is cut into blocks of eight sides. A block is projected only if its box,
in Earth-centred metres, can be nearer than the best so far. The box allows 0.1 % and 1 cm for safety: within the 20 km
that a line may span, the plane shortens a distance by less than 0.01 %. The last search keeps its exact answers, so
`distance` after it is free. Near a rounding tie the stored position replaces a long calculation. Sharing one plane
between rules would save at most the projection itself, 3 to 8 % of a run.

**Idea 2.** Rules that search judge things in the order of the search tree, unless the rows are nearly in it already.
Handles, ids and the sorted report stay. Storing positions in that order too was tried and removed: it slows rules that
walk the rows. **Sorting the rows in the file wins more**, 31 % on main with one worker (17.2 to 11.9 s).

**Idea 3.** The compiler could see `check(distance(a, b) >= limit)` where nothing else uses the distance, and call a word
that takes the limit. The limit is known only when judging, with exceptions, profile and rounding. Recorded passes and
explain need the exact value. A pair needs both planes, and already has its distance from the search. Omitted rows must
still turn a pass into a gap, and the word must record the same touches and missing drawings. It fits 2 rules of the park,
`post.clear` and `post.room`. 5 others, such as `post.near`, need an upper bound instead.

## What was compared, and what could still differ

2,474 pairs of native reports had the same bytes, with 22,437 findings, 8,834 gaps, 31,554 passes, pins and 5,616 stops:
every map of the repository and 300 invented parks, whole and damaged, with 1 and 4 workers, batches on disk, few steps
and text. So did all reports in the table. `make hunt`, the engine tests and the comparison of hosts pass.

* A rule that keeps something from one thing to the next can answer differently in another order. Its examples already run in
  both directions to find that.
* A rule that stops is judged again in the order of the rows, to name the same row. That costs time.
* The margin of the box rests on the limit of 20 km for one line. Whoever raises that limit has to work it out again.
* **Main has a bug that this study found.** In WebAssembly, addresses past 2 GiB were read as negative, and rules stopped:
  one on main with the sparse map of 1,000,000 rows, six with the prototypes. The branch has the fix as a commit of its
  own. With it both agree with the native host. The times for that size are from after the fix.

## Measure again

```bash
uv sync --locked && make measures && .venv/bin/python bench/full_size/build.py
python3 bench/full_size/park.py target/sparse.json 100000
node bench/engine_speed/order.mjs crowded 16667 target/crowded.json
node bench/engine_speed/order.mjs random target/sparse.json target/random.json
python3 bench/engine_speed/run.py --runs 9 main=OLD both=NEW -- target/sparse.json target/crowded.json target/random.json
uv run --locked python -m bench.engine_speed.same OLD NEW 300
```

`OLD` and `NEW` are two builds of `lox-judge`, here both without link-time optimisation. For the page host give
`"both=node bench/engine_speed/web.mjs ENGINE.wasm page/rules.mjs"` with `--jobs 1`.

## If none of this is enough

Start with the rows: let the exporter write them by place, and use the packed format, which already cut loading from
10 to 1.3 s ([full-size runs](../bench/full-size.md)). Then use more than one
worker to load and to write the report, since four workers wait for both. In the engine, the joint sweep of rules that
ask for the same neighbours halved the work of two rules by hand (branch `design/next-compiler`). It needs the compiler
to prove which rules fit.
