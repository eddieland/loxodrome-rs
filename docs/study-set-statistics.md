# What a set of rules asks twice

**An experiment.** Give `lox profile` a folder of rules and one map. It counts what the rules ask the engine and gives the most that four changes could save there. We invented both sets below. **Neither shows what real sets look like.**

## Run it on your own rules

```bash
lox profile park --map map.json --text
lox profile park --map map.json --share set.txt
```

Work where the imports start, as for `lox judge`. The first names your rules, files, kinds and fields, and so does `--json`. The second is for somebody else. It writes a new file without names, prints it for you to read, and sends nothing. Rule 1 is the dearest. `--key key.txt` beside it writes, for you alone, which rule has which number. Use a quiet computer.

**What a file without names still gives away:** how many rows each judged kind has, how dense things lie, what kind of check each rule is (from the words it asks), which rules look for the same things, and how many judgements broke off on a gap.

## What it says on the park

The 45 rules take 282 ± 5 ms on 6,144 things. Four of them stop there by design. To repeat it: `make bench`, then `make profile rule=tests/park map=target/bench/large.json`.

| Where the time goes | | What a change could save | At most |
| --- | ---: | --- | ---: |
| Measuring | 52% | Batch each rule's work | 109 ms (39%) |
| Stepping from thing to thing | 23% | Share searches | 21.9 ms (7.8%) |
| Searching | 12% | Remove crossings | 15.6 ms (5.5%) |
| Reading rows | 7% | Start fewer modules | 1.5 ms (0.5%) |
| Everything else, less 6% of error | 5% | | |

The ceiling for batching is the weakest. It assumes that a rule decides in no time, and it includes the crossings, so don't add those two.

* **Measuring takes half of the time**, and none of the four changes touches it.
* **Of what sharing could save, 9.3 ms are easy to gain.** Those searches ask exactly what another rule asked. Nearly all are in `post.clear` with `post.room`.

**An invented camp.** It has 25 rules in the styles of several imagined authors, on 19,848 things, and takes 287 ± 5 ms. Searches take 54% of that. The ceilings are 112 ms (39%) for sharing, 112 ms (39%) for batching, 10.6 ms (3.7%) for crossings and 0.9 ms (0.3%) for starting. Of 84,182 searches 79,709 start where another one does. Only 15,316 ask exactly the same again: 30 ms (10%), easy to gain. The camp and the map below are not in the tree: `git checkout 5582f1114437 -- bench/camp bench/posts.py`.

## Against Experiment 1

On the branch `design/next-compiler` two rules were joined by hand, which saved 47% and 56% in one sweep.

| Posts | | Whole | Share searches | Batch |
| ---: | --- | ---: | ---: | ---: |
| 10,000 | ceiling here | 43 ms | 19% | 55% |
| | saved there | 82 ms | 4.9% | 0% |
| 100,000 | ceiling here | 724 ms | 22% | 48% |
| | saved there | 972 ms | 8.3% | 20% |

* **The ceiling for sharing holds**, also for an earlier run there that saved 12% and 13%. The easy part is 9% at both sizes.
* **It holds for wider searches.** One rule looked for tents, another for tents and trees from the same spots. One search for both saved 18.6 ms, and the ceiling was 23.1 ms.
* **This computer was not quiet.** Most runs at 100,000 posts said `cannot tell`.

## How it measures

Clean times come from runs without counters. They take turns with runs that have a clock around each engine word, less the clock's own cost. A rule's own code is what remains. Below zero, it shows the error of all parts, as the 6% do on the park.

One wide search could serve all that start from one spot, whatever kinds and reach they ask for. It takes at least as long as the dearest of them. So **the ceiling for sharing is all of them less the dearest**, for each spot. A thing that is a point and its position are one spot. A vertex of a line and the whole line are two.

A `?` marks a time within its noise. If the runs differ by more than 10%, each ceiling says `cannot tell`, even where there seems to be nothing to save. The ceiling for batching also says so if the clock costs too much around many short calls. An ordinary judge runs no new code. Tests compare findings, gaps and passes with and without counting.

## What the numbers cannot tell

* **What a change would save.** Keeping an answer, cutting it to a smaller reach and filling batches all cost time.
* **What one module for many rules saves.** It still asks the engine, so only some crossings go.
* **The page, or one edit.** All times are for a whole map in the native host.
