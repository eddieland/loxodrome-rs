# What a set of rules asks twice

**An experiment.** Give `lox profile` a folder of rules and one map. It counts what the rules ask the engine and gives the most that four changes could save there. We invented both sets below. **Neither shows what real sets look like.**

## Run it on your own rules

```bash
lox profile park --map map.json --json > set.json
```

Work where the imports start, as for `lox judge`. Use `--text` to read it in a terminal. The report has counts, times, ratios and rule numbers. It has no names, paths, settings, ids or places, so you can hand it on. The counts still say how big your map is. `--names` adds rule ids, kinds and distances. Keep that form to yourself. Use a quiet computer and allow a minute or two.

## What it says on the park

The 45 rules take 288 ± 3 ms on 6,144 things. Four of them stop there by design. One more file must not build. Repeat this with `make profile rule=tests/park map=target/bench/large.json` after `make bench`.

| Where the time goes | | What a change could save | At most |
| --- | ---: | --- | ---: |
| Measuring | 50% | Batch each rule's work | 103 ms (36%) |
| Stepping from thing to thing | 22% | Remove crossings | 16.2 ms (5.6%) |
| Searching | 12% | Share searches | 9.4 ms (3.3%) |
| Reading rows | 7% | Start fewer modules | 1.4 ms (0.5%) |
| Crossing and everything else | 12% | | |
| The rules' own code, as what remains | −4% | | |

Batching counts all time of a rule outside searches, measurements and reads. That includes the crossings, so don't add those two.

* **Measuring takes half of the time**, and none of the four changes touches it.
* **Only two pairs of rules share searches.** `post.clear` with `post.room` could save 8.8 ms, `chute.band` with `chute.crossings` 0.3 ms. The compiled code alone shows both pairs.
* **Batching has the highest ceiling and the weakest.** It assumes that a rule decides in no time.

On a park eight times as large the shares are 35%, 4.8%, 3.4% and 0.07%.

**An invented camp.** `bench/camp` has 25 rules in the styles of several imagined authors, on 19,848 things. Searches take half of its 198 ms. The ceilings are 35% for batching, 3.6% for crossings, 10% for sharing and 0.3% for starting. Of 84,182 searches 11,010 repeat one of another rule and 4,306 repeat one of the same rule. The author can remove the second kind without a new compiler.

## Against Experiment 1

On the branch `design/next-compiler` two rules were joined by hand. `bench/posts.py` draws the same map.

| Posts | | Whole | Share searches | Batch |
| ---: | --- | ---: | ---: | ---: |
| 10,000 | ceiling here | 40 ms | 9.6% | 49% |
| | saved there | 82 ms | 4.9% | 0% |
| 100,000 | ceiling here | 431 ms | 9.5% | 53% |
| | saved there | 972 ms | 8.3% | 20% |

* **The ceiling for sharing holds.** A throwaway host that kept shared answers on this computer saved 4.9% and 5.5%, or 9.0% and 8.6% if keeping them were free.
* **An earlier run there is above it**, with 12% and 13%. The times there varied by as much as sharing saved, so we can't settle this.
* **The joint sweep** saved 47% and 56%. Sharing and batching together allow about 60% here. The sweep also measured each nearest point once, which none of the four changes does.
* **The split agrees.** `post_clear` spent 36% searching, 13% measuring and 5% crossing there, and 38%, 16% and 6% here.

## How it measures

Clean times come from runs without counters. They take turns with runs that have a clock around each engine word, and the clock's own cost is taken off. Two tiny modules give the price of a crossing. A rule's own code is what remains. Below zero, it shows how far off the parts are.

A `?` marks a time within its noise. If the runs differ by more than 10%, or the parts exceed the whole by that much, each ceiling says `cannot tell`. An ordinary judge runs no new code. Tests compare findings, gaps and passes with and without counting.

## What the numbers cannot tell

* **What a change would save.** Keeping an answer, cutting it to a smaller reach and filling batches all cost time.
* **What one module for many rules saves.** It still asks the engine, so only a part of the crossings goes.
* **What comparing with a limit costs.** It counts as part of the step to the next thing.
* **Anything about the page or one edit.** All times are for a whole map in the native host.
* **What the code hides.** A kind or reach that the rule calculates says `unknown`. Only the counting run sees it.
