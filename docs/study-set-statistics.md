# What a set of rules asks twice

**An experiment.** Give `lox profile` a folder of rules and one map. It counts what the rules ask the engine, and how much time certain changes could take away. We invented both sets here. **Neither shows what real sets look like.**

## Run it on your own rules

```bash
# On a quiet computer.
lox profile park --map map.json --text
lox profile park --map map.json --share set.txt
```

Work where the imports start. The first names your rules, files, kinds and fields, and so does `--json`. The second writes a new file without names for somebody else, prints it for you to read, and sends nothing. Rule 1 is the dearest. `--key key.txt` beside it writes, for you alone, which rule has which number.

**What a file without names still gives away:** how many things the map has and how many rows each judged kind, how long each rule takes, how many rules did not build, how dense things lie, what kind of check each rule is, which rules look for the same things, and how many judgements broke off on a gap.

## What it counts

| What is counted | The only change that it limits |
| --- | --- |
| All searches | Any change to searching |
| Searches from one thing that one search could answer | One search around each thing, wide enough for every rule |
| Crossings between rules and engine | Calls that cost nothing, with as many of them |
| All but searches, measurements, reads, starts and reports | A rule that decides on all things at once, in no time |
| All module starts but the quickest | One start for the whole set |

For the second line a thing and all places on it are one origin. The dearest search from each stays, since the wide one takes at least as long. One search for several things could save more. So can asking once and not four times, since calls and lists go too. The first line includes the second, and the fourth the crossings. Don't add those.

## What it says on the park

The 45 rules take 290 ± 8 ms on 6,144 things. Four of them stop there by design. The camp's 25 rules, written as several people might, take 196 ± 1 ms on 19,848 things. To repeat the park: `make bench`, then `make profile rule=tests/park map=target/bench/large.json`. For the camp and the posts below: `git checkout 5582f1114437 -- bench/camp bench/posts.py`.

| What is counted, in ms | Park | Camp |
| --- | ---: | ---: |
| All searches | 36.0 (12%) | 109 (56%) |
| Searches from one thing that one search could answer | 22.6 (7.8%) | 86.7 (44%) |
| Of these, the same question again: easy to gain | 9.4 (3.2%) | 21.7 (11%) |
| Crossings between rules and engine | 14.5 (5.0%) | 7.8 (4.0%) |
| All but searches, measurements, reads, starts and reports | 103 (36%) | 72.2 (37%) |
| All module starts but the quickest | 1.5 (0.5%) | 0.6 (0.3%) |

**Measuring takes half of the park's time**, and none of these changes touches it. What is easy to gain is nearly all in `post.clear` with `post.room`.

## Against real changes

Two rules joined by hand on the branch `design/next-compiler` saved 47% and 56% in one sweep.

| Posts | | Whole | Sharing | Batching |
| ---: | --- | ---: | ---: | ---: |
| 10,000 | counted here | 40 ms | 21% | 57% |
| | saved there | 82 ms | 4.9% | 0% |
| 100,000 | counted here | 724 ms | 22% | 48% |
| | saved there | 972 ms | 8.3% | 20% |

* **One search around a path.** `path.lit` of the camp searches at every corner. One search around the whole path saved 6.9 of its 15.4 ms, and 11.0 ms were counted.
* **One search for more kinds.** One rule looked for tents, another for tents and trees. One search for both saved 18.6 ms, and 23.1 ms were counted.

## How it measures

Clean runs take turns with runs that have a clock around each engine word, less its own cost. A rule's own code is what remains, with the errors of all parts. Each limit has twice its noise added. A `?` marks a time within its noise. If the runs differ by more than 10%, each line says `cannot tell`. Most runs at 100,000 posts did. An ordinary judge does not count. It took 98.9 ms at 10,000 posts, and 99.0 ms without this work. Tests compare its answers with those of a counted run.

## What the numbers cannot tell

**What a change would save.** Keeping answers and filling batches cost time. One module for many rules removes only some crossings. **The page, or one edit.** All times are for whole maps, outside a browser.
