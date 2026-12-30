# Ordering and following links

See [First by id](../RULES.md#first-by-id) and [Connected walks](../RULES.md#connected-walks)
for the three spellings. Both are library operations. The hosts continue to read the
same modules, without a new engine import, schema field, manifest version or permission.

## What is complete

A link list resolves every target before sorting. Duplicates remain. Reading the pace of
the first walk needs just that pace. Ordering by pace needs every pace, including that
of a singleton. Negate the key for largest first. Reading ties always use ids in the
same direction. The helper keeps ordinary Python, JavaScript and Rust comparisons
unchanged. In particular a generic stable sort by pace would retain input order for
equal paces. A rule cannot rely on map row order or inspect an id.

The neighbour function describes a directed edge. In the park, crossing a kerb
costs one step even though it takes two property reads. A cycle never adds the
start. Discover a thing once, sort each whole layer and expand in that order.
A limit checks that **all** reachable things are within that many steps. The last
layer must still resolve its neighbours. Zero accepts a leaf or self-loop. A
negative limit or any new thing beyond the limit gives `cannot_measure`.
If two branches are incomplete the first reported gap depends on expansion order
and on the order of reads within a step.

Declare the usual schema properties, including both reverse columns. The generated
module reads them normally and the existing piece planner follows used links to
closure, even with a finite step guard. A worker with a missing required row must
report a gap. An absent target in a complete map can have a schema finding too.
In a window the map supplier must justify incoming coverage of each reverse
column, here `walk.left` and `walk.right`, at **every** kerb visited. See
[survey windows](coverage.md). A hop can cross an arbitrary distance.
A rule doing a spatial search still needs its usual spatial declaration.
A [reading horizon](numbers.md) limits what a reading can establish. A hop limit
alone says nothing about how many branches exist. Neither operation treats a
partial list as evidence or infers a bound from an incomplete count.

## Cost per start

For n things the shared compiler uses a stable bottom-up merge, O(n log n)
comparisons and linear working memory. It charges a pass before starting it.
Traversal takes O(V + E) discovery work for V vertices and E neighbour
occurrences, plus the cost of evaluating the function and ordering each layer
of width w in O(w log w). The compiled guest uses a sparse bitmap of handles,
two reusable frontiers and the returned list. Guest allocations for intermediate
link lists, concatenations and merge buffers live until the end of a judgement.
The interpreter and Rust library use sets. Every call starts afresh.

Running from all V members of one cycle still takes quadratic work. A two-way
star of 10,000 walks needs 100,000,000 visits to count from every walk, even
with a two-step guard. If only those counts are needed, compute component
sizes once on the complete undirected map and supply the size minus one for
each walk. Recompute after edits and leave an uncertain count unknown.
Directed links can give different counts from different starts.

Cutting can replicate an entire component across workers. A future engine
word could stream
adjacency and share an index for a fixed set of columns. It would need an ABI and
dependency description, memory and fuel charges, precise invalidation on edits
and the same checks for coverage, gaps and piece completeness. A component size
cache alone cannot answer directed reachability or order a layer by distance
from a particular start. No such cache is assumed here.

## Reproduce

Build the native host, page engine and probes from the repository root.

```sh
cargo build --locked -p loxodrome-host
make page/engine.wasm
uv run --locked python -m bench.links
d=target/links
target/debug/lox-judge --timings --record-passes --budgets "$d/five.toml" \
  "$d/schema.json" "$d/cycle-1000000.json" "$d/cycle-5.wasm"
node bench/links.mjs cycle 1000000 5
```

Use `cycle` for a directed ring with one outgoing link per stage or `order`
for one list of all stages in reverse id order. There is one drawn board and
one judgement. The scripts generate 1,000, 10,000, 100,000 and 1,000,000
undrawn stages. The limit is deliberately one so a successful run prints the
count in a finding (exit 4). A stop supplies no count. For defaults omit
`--budgets` and use the module ending in `-1.wasm` and multiplier 1 on the page.
For the largest order probe use `twenty.toml` and multiplier 20. These are
local benchmark allowances. No park or deployment budgets change.

## One run on Linux

AMD EPYC 9V74, four CPU quota, other builds running. Single cold runs,
development native host and the page engine under Node. Times are wall seconds
for the rule after map loading. Native fuel includes 5,000 per engine word.
Fuel counts in the table and the queue comparison are rounded.
Peak RSS in MiB includes the process and map. The last column gives the size
of the page rule's own WebAssembly memory. These are observations with noisy
timings. The two hosts have different meters.

| Input | Budget | Native s | Native fuel | Native RSS | Page s | Node RSS | Guest MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cycle 1,000 | 1 | 0.005 | 15,000,000 | 21 | 0.015 | 54 | 0.06 |
| Cycle 10,000 | 1 | 0.046 | 154,000,000 | 31 | 0.030 | 65 | 0.50 |
| Cycle 100,000 | 1 | 0.55 | 1,540,000,000 | 34 | 0.18 | 145 | 4.31 |
| Cycle 1,000,000 | 5 | 11.11 | 15,390,000,000 | 128 | 0.40 | 902 | 39.06 |
| Order 1,000 | 1 | 0.030 | 35,000,000 | 21 | 0.038 | 56 | 0.06 |
| Order 10,000 | 1 | 0.54 | 431,000,000 | 32 | 0.091 | 65 | 0.44 |
| Order 1,000,000 | 20 | 53.94 | 60,500,000,000 | 244 | 2.53 | 969 | 31.31 |

At 1,000,000 stages, loading and linking on the native host took 48 s for
the cycle and 63 s for the sort. Both rules stopped at the default budgets.
The native host exhausted its 5,000,000,000 units of fuel per thing, and
the page reached its 16 MiB guest memory limit. At 100,000 stages, the
native host also ran out of fuel for the sort. The page finished in 0.70 s.
At 5× the budget, the page sorted 1,000,000 stages and the native host
exhausted 25,000,000,000 units of fuel.

With `--rule-steps 1000000` the native 1,000-stage cycle stopped after one
call at 995,491 fuel, short of the next engine word. A stop discards partial
answers. Compare verdicts when both have sufficient resources. Compiled
Python and TypeScript have a separate base allowance of 200,000,000 steps
per call. The budget multiplier scales that allowance.

The measurements cover one start and simple links. They do not establish
a safe size for dense graphs, repeated starts, Rust guests or a browser tab.

## Against the old park queue

The full-size park's `path.network` includes the start, hence
`1 + len(reachable(one, lambda stage: stage.ahead))`. With passes recorded
and build identifiers removed, the reports matched the old queue at
`954d37f` on both of these native runs.

* `python -m bench.full_size.park target/country.json 10000` gave 1,000
  passes. Fuel went from 69,100,000 to 82,400,000.
* 100 groups of 12 paths gave 610 passes and 590 findings. Each path
  had zero to four directed links drawn with replacement from its group
  using Python `Random(241)`, `randrange(5)` then `choices`. Fuel went
  from 212,200,000 to 244,100,000.

There is overhead for the bitmap and deterministic layers on small graphs.
With several broken branches the first gap can differ from a queue that
expanded neighbours in input order.
