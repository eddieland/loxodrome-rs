# Profiling

A correct rule can still take too long. Start by asking which line accounts for the time. The profiler works for Rust, Python and TypeScript. To investigate a wrong answer, [[Debug a rule]] first. A settings profile belongs on [[Rules]].

For a first run from the repository root, use `make bench` to create a map and check the hosts. Then profile one rule on that map.

```bash
make profile rule=tests/park/rules/slide_gap.py map=target/bench/large.json
```

Read the largest costs first. [The profiling skill](https://github.com/eddieland/loxodrome-rs/blob/main/skills/lox-profile/SKILL.md) shows how to act on them. The rest of this page explains where those numbers come from.

## Measuring the engine

`make bench` builds the native host in release mode, the engine that a page loads and six rules from the three languages. It checks their examples first. The two hosts get the same modules and JSON, drawn by [`maps.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/bench/maps.mjs). Each pair of lines shares a post. One rule asks how far apart they are at every drawn position of one line. Their sizes double from 4 to 256 positions. Other rules look around a point, follow links, measure areas and slopes, and ask for properties that can be missing.

Each run opens a fresh map including its schema, judges all six rules including the report, then moves one post. The third time is for the edit alone. A second full judgement checks its effect outside the clock. Making the map files, reading them, compiling rules and comparing reports take none of the three times.

The first three runs warm up each host. The numbers are the median of the next eleven and the median absolute deviation from it. `RUNS=21 SEED=17 make bench` changes both. Raw samples in milliseconds lie in `target/bench/SIZE.HOST.json`, one triple per run in that order.

Every run has to give the same two reports and the same lists of changes. Their SHA-256 covers the full native JSON, including the order, gaps, problems and shown places. The page must agree on every field. See [the comparison](https://github.com/eddieland/loxodrome-rs/blob/main/bench/run.mjs).

For Python run `uv run --locked python -m bench.answers` after `make bench`. It times the same six rules on each loaded map and compares their findings and gaps with the native report. Each entry in `SIZE.python.json` is one judgement time in milliseconds.

The [benchmark notes](https://github.com/eddieland/loxodrome-rs/blob/main/bench/README.md) show how to sample native and WebAssembly functions and what the first profiles found.

## One look at a time

Timing every call would slow the rule down. Instead, [`measure.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/measure.rs) judges the map again for each question.

1. **How long for the whole map?** At least five runs without instrumentation provide the baseline.
2. **How long is each thing?** A clock around each judgement, in both orders, because whatever comes first pays for the start. The shortest time counts.
3. **Which function runs?** A clock ticks about every 200 microseconds, and at each tick the calls are written down. Its steps are uneven, so that they do not fall in with a loop of the rule.
4. **What is asked how often?** Each word is counted. The profiler looks for repeated questions and records the source line when it can. It looks more closely at the ten slowest judgements.

Multiply a line's share of samples by the baseline time. This estimates what the line costs in an ordinary run.

The report separates rule code, measurements, engine calls, startup and overhead around the rule. Compiling the module to machine code happens once per process and has its own time.

## A whole folder

**This is an experiment, and it can change or go.** Give `lox profile` a folder to see what its rules ask twice on one map, and how much time sharing searches, batching or fewer modules could take away. Each number names what it counts and the one change that it limits.

```bash
lox profile park --map map.json --text
```

The report has the names of your rules, files, kinds and fields, on screen and with `--json`. To hand it on, add `--share set.txt`. That writes a new file with rule numbers and no names, and prints it for you to read first. It sends nothing. `--key key.txt` beside it keeps, for you alone, which rule has which number. With `--json`, `--anonymous` leaves the names out too. If one of these fails, it says only at which step. The same command without the option says why. Read [what the numbers say and what they cannot tell](https://github.com/eddieland/loxodrome-rs/blob/main/docs/study-set-statistics.md) before you decide anything with them.

## Back to the lines

The module for a profile is built with lines in it. The source depends on the language.

| Language | Where the lines come from |
| --- | --- |
| Python and TypeScript | `lox-compile --lines` writes them as DWARF |
| Rust | The compiler writes them, and `lox-schema finish-lines` keeps them |

[`lines.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/lines.rs) reads DWARF.

Time in a library function counts towards the source line that called it. The report identifies the language support code.

Use a normal build for deployment. For Python and TypeScript the code is the same with lines and without. For Rust the lines need a build of their own, in the folder `target/lines`, or each change between the two would build everything anew.

## The same question again

A loop sometimes asks the engine for the same thing on every turn.
The `again` count for a word includes the second and later calls with
matching inputs in one judgement. Two places can have different handles
even when both were made by asking for the same vertex. The profiler
can recognise that case by following the calls that made the places.
See `a_place_is_the_same_whatever_its_number` in [`looks.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/tests/looks.rs).

**A zero can miss work.** In [`chute.steep`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/chute_steep.py)
the height at the middle of three positions is read for both stretches.
The two reads can use different geometry tickets. The local count then
misses the repeated height. Inspect the code on a busy line even when
the profiler found no repeats.

[`words.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/words.rs) says of each word whether it is a question, what it takes, and whether it goes through every position of a line. A new word of the engine has to be added there. The test `each_word_of_the_engine_is_explained` fails until it is.

## Repeated across judgements

Suppose a rule asks for the same mean twice while judging A and twice
while judging B. The second call for each counts in `again` (two of
four calls). The first call for B counts in `across` (one of four).
Two occurrences of the same written link are also two judgements.
A new map starts at zero.

The profiler matches selected engine calls, including calls inside
schema measurements. It compares profiles by field, ordered lists of
map lines, slices and arguments, down to the bits of each floating
point value. Both counts omit temporary lines, places made on them
and their profiles. A joined line can grow between calls. The profiler
also skips places from readings whose origin it cannot follow. Across
judgements it leaves out searches and operations that can depend on
the judgement plane. Use `words[].calls` for all calls to a word.
The denominator in `across` covers only calls considered for matching.

Each `ms` in `across` estimates time spent in recognised repeats.
The profiler splits the word's sampled time in proportion to timings
of the engine calls in the counting pass. It times each call before
looking up its source. Short calls are noisy and a word with no samples
gets zero. A repeat may be necessary and using a saved answer takes time.

### Limits

The history holds up to 32,768 questions per rule and map, including
prefixes of line lists. The same limit applies to each table of handles
and local questions within a judgement. When a table fills the profiler
still counts calls and checks entries it kept. It marks repeat counts
as lower bounds with `repeats_lower_bound` and gives the limit in
`repeat_limit`. Under `across`, `untracked` counts calls it could not
check after hitting the limit, by word and line.

For repeat counts the profiler keeps the innermost source line it can
find. It keeps up to 32,768 instruction offsets and 32,768 totals by
word and line per rule, including space for calls without a line.
If a location does not fit, `repeat_sites_limited` is true and its
calls still count without a line. These limits apply to repeat tracking.
The map, judgement records and stacks sampled by the clock have their
own memory costs.

## Growth

A rule can be quick on this map and very slow on one with longer lines. [`growth.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/growth.rs) groups judgements by doubling ranges of positions read, things read or positions on the judged shape. It reports a fit only when enough sizes are represented. A fit of at least 0.8 and a slowdown of at least threefold when the size doubles trigger a hint to look for repeated comparisons.

## Hints

[`hints.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/hints.rs) writes `Try next`. A hint needs a number behind it, and at least 15 % of the time that it is about. A hint that explains another comes first. Asking for the whole line on every iteration can also explain steep growth. Moving the call outside the loop fixes both.

## What changed

Each run keeps its module and report for the next comparison. When the modules run in turns, the time ratio must exceed 1 plus the larger of 5% and twice the measured noise, with no reversal in which module is faster. Comparing with a saved report uses 15% and three times the noise. See [compare.rs](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/compare.rs).

It also compares what the two say about the map. A faster run with a different verdict needs investigation.

## A cost that is the same everywhere

Wall time varies between runs. The JSON `cost` gives three repeatable counts per thing. It counts module steps, questions to the engine and positions charged for those questions. A nearest search counts the full line even when a box lets it skip edges. This keeps comparisons meaningful across engine versions.

The first thing pays for startup and is left out. `ns` combines the three counts with fixed weights. Use it to compare editions of a rule. It is not elapsed time. The test is `a_cost_is_the_same_each_time_and_without_what_starts_a_module`.

The profiler charges the same extra steps as the native host for the positions and pieces of a profile. Look in the step count for that work. The positions column only knows about words given a thing or place directly. [Time one question and five](https://github.com/eddieland/loxodrome-rs/tree/main/bench/along) with `make bench-along`.

## In a page

[`profile.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/profile.mjs) does what a page allows. The clock of a browser can have steps that are longer than most judgements. When timing a thing on its own, it repeats the judgement until the shortest of three batches spans enough clock ticks. The first batch may also pay to project a line into the plane. The report gives the clock step in `clock_ms` and says how many things there is time for in one picture. It knows no functions and no lines. Those are in the tools of the browser, where each look leaves a mark.

## If you change it

`make test-profile` checks function names and source lines for `post.near` in all three languages. It also profiles a Python rule that calls a shared measurement. [`looks.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/tests/looks.rs) has cases with small modules. If a name in the JSON gets another meaning, `FORMAT` in [`lib.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/lib.rs) goes up.
