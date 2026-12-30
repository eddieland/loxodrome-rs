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
4. **What is asked how often?** Each word is counted. The profiler records the source of comparable questions across judgements and looks for loops in the ten slowest things.

Multiply a line's share of samples by the baseline time. This estimates what the line costs in an ordinary run.

The report separates rule code, measurements, engine calls, startup and overhead around the rule. Compiling the module to machine code happens once per process and has its own time.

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

The most common mistake is to ask the engine in a loop for something that does not change. So the profiler finds questions that were asked before in the same judgement. Two places can be the same and have two numbers, since each word that gives a place gives a new one. So [`look.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/look.rs) compares a place by how it was asked for, and not by its number. The test is `a_place_is_the_same_whatever_its_number`.

[`words.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/words.rs) says of each word whether it is a question, what it takes, and whether it goes through every position of a line. A new word of the engine has to be added there. The test `each_word_of_the_engine_is_explained` fails until it is.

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

## Repeated across judgements

Suppose a rule asks for the same mean twice while judging A and twice
while judging B. The second call for each is a repeat within a judgement
(`again`, two of four calls). The first call for B repeats a question
from A (`across`, one of four). Each call can count as a repeat only
once. A new map starts at zero. Counts and lines come from the counting
pass, including quick judgements.

For profiles the question includes the field, ordered line lists, slices
and arguments (including the bits of floating point values). For places
and geometry tickets follow the operations that made them. Omit unknown
origins, temporary lines, searches and operations whose plane depends on
who is being judged. The count covers comparable core calls, including
calls inside schema measurements. It cannot identify arbitrary repeated
expressions in a rule.

The profiler times the engine operation in the counting pass, before
looking up its stack. It divides that word's sampled time in proportion
to these timings. Each `ms` in `across` estimates time in repeats alone.
Short calls are noisy and a word with no samples gets zero. This is no
promise of a saving. Reading the answer still takes time.

The profiler remembers up to 32,768 distinct questions per rule and map,
including prefixes of ordered line lists. Each table for handles and
questions within one judgement has the same limit. Once a table fills,
the profiler still counts every call and checks the entries it kept.
It skips new entries and reports repeat counts as lower bounds. In JSON
look for `repeats_lower_bound` and `repeat_limit` on the rule. Under
`across`, `untracked` counts calls the profiler could not check for
that word or source line after reaching the limit.
