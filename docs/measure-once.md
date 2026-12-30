# Measure once

## Review of `0003faf` · engine deferred to 0.2.0

**Make a first measurement cheaper when nobody asks again.** Look at
the cost of looking up, copying and retaining a new pair of banks.
Compare unique cheap widths with reuse off, and keep the saving on
repeated widths. The review found no wrong answers and confirmed the
engine's memory bound. This decision supersedes the 0.1.x proposal below.
Only the profiler goes forward for 0.1.1.

| Review case | Before | With the change | Difference |
| --- | ---: | ---: | --- |
| Unique cheap widths | 112 ms | 139 ms | 27 ms slower (24%) |
| Repeated widths | — | — | Up to about half the time saved |
| Profiler, 2 million distinct questions | 35 MiB | 413 MiB | 378 MiB more |

The last row concerns the profiler's question history, separate from the
engine's bounded store. The measurements below are the original experiment.

**Keep the rule. Reuse the profile in the engine.** On 400 walks,
400 widths serve 1,994 requests. Another worker or a reader after
eviction calculates again. Existing modules need no rebuild.

## [The Python rule](../bench/width/rules/odd_width.py) before and after

```python
@rule("walk.odd_width", version=1, limit=AtMost("max_difference_mm", Length))
def odd_width(walk: Walk) -> Measured:
    """A walk is about as wide as the walks beside it."""
    worst = mm(0)
    width = paired_gap(walk.left, walk.right).mean()
    for other in walk.beside:
        difference = abs(width - paired_gap(other.left, other.right).mean())
        worst = max(worst, difference)
    return Measured(worst).at(walk.left[0].start())
```

TypeScript keeps `pairedGap(walk.left, walk.right).mean()`.
Rust keeps `paired_gap(walk.left()?, walk.right()?)?.mean()?`.

The [profiler](wiki/Profiling.md) on its own found 399 repeats in 400
widths on line 10. A neighbour saw those walks first. Line 12 repeated
1,195 of 1,594. In an 818 ms debug run on the base engine, repeats
cost an estimated 99 ms on line 10 and 306 ms on line 12, including
opening and summarising. With reuse the profiler times hits too.

## [Measurements](../bench/width/README.md)

Interpreted Python 3.12 on Linux, **median CPU ms / peak process MiB**.
One warmup then 15 runs, three at 100,000 and seven for the original
park rules. Each walk has up to two neighbours per side. Solo has none.
Cheap keeps just the endpoints. Park pairs slide and net drawings.

| Walks | Base | Python helper | Engine |
| --- | ---: | ---: | ---: |
| Row, 400 × 64 edges | 65.6 / 47.9 | 22.6 / 47.9 | 29.6 / 47.9 |
| Row, cheap | 48.4 / 22.8 | 19.8 / 22.9 | 36.1 / 22.8 |
| Park, 1,024 pairs | 200 / 96.8 | 87.6 / 95.6 | 131 / 97.4 |
| Park, cheap | 70.1 / 27.0 | 34.2 / 27.3 | 55.1 / 26.9 |
| 100,000 × 16 edges | 11,028 / 2,180.0 | 5,959 / 2,180.1 | 10,549 / 2,179.9 |
| 100,000, cheap | 7,713 / 697.3 | 6,369 / 720.5 | 9,215 / 698.6 |
| Solo, 400 × 64 edges | 12.9 / 47.8 | 25.0 / 47.8 | 22.0 / 47.7 |
| Solo, cheap | 7.7 / 22.2 | 5.1 / 22.1 | 5.6 / 22.1 |
| Original six park rules | 430 / 110.3 | — | 341 / 110.5 |

The engine saved 36 ms on the row but added 9 ms on solo and 1.5 s on
100,000 cheap walks. Median absolute deviations reached 23%. Small
differences are inconclusive. Peak RSS includes loading, which can mask
the cost of retaining answers.

The compiled rule in Node 24 took 95 → 29 ms on the row and 192 → 80 ms
on the park. At 100,000 walks, median main-thread CPU time went from
5.03 to 2.56 s for 16 edges and 1.52 to 1.58 s for one edge. Reports,
raw means and fuel matched. Tests cover reversal, selection, coverage,
edits, replay and a threaded cut. Other schedules and real maps remain
unproven.

## What a hit means

Each reader still reads links and lines, checks coverage and applies settings.
The field and ordered line lists identify a paired or height track and its
exact summary. Missing height gives each reader a fresh gap naming its line.
Each new handle pays for opening and its first summary. Later summaries on
that handle pay only the ordinary charge. Low fuel stops the same operation.

Full rule runs, map switches and edits clear the table. Selections on one
snapshot can share it. Each worker keeps 65,536 input positions at most,
oldest out first. The row needs 52,000. Oversized tracks, temporary lines
and nearest profiles bypass it. Sections compute their own summaries.

The faster Python helper kept up to 100,000 widths. Hits skipped reads
that edits need. Engine lookups never call rules, so neighbours can name
each other without recursion. Modules remain stateless.

**0.1.x** can take either change independently with format 3 and core 3.
Waiting costs visibility and speed. Keep a general helper for **0.2.0**
and its one rebuild. It needs purity checks, dependency and gap replay,
fuel rules and cycle rejection. Adding an import now strands new rules
on old hosts. Saving state in a module makes order matter.
