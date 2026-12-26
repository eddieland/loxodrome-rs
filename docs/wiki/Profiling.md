# Profiling

`make profile rule=FILE map=FILE` says where a rule spends its time, by the functions and lines that its author wrote. It works the same for each language. How to use it is in [AGENTS.md](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md#if-it-is-slow). This page is about `profile/`, and about its small counterpart in a page.

## Measuring the engine

`make bench` builds the native host in release mode, the engine that a page loads and six rules from the three languages. It checks their examples first. The two hosts get the same modules and JSON, drawn by [`maps.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/bench/maps.mjs). Each pair of lines shares a post. One rule asks how far apart they are at every drawn position of one line. Their sizes double from 4 to 256 positions. Other rules look around a point, follow links, measure areas and slopes, and ask for properties that can be missing.

Each run opens a fresh map including its schema, judges all six rules including the report, then moves one post. The third time is for the edit alone. A second full judgement checks its effect outside the clock. Making the map files, reading them, compiling rules and comparing reports take none of the three times.

The first three runs warm up each host. The numbers are the median of the next eleven and the median absolute deviation from it. `RUNS=21 SEED=17 make bench` changes both. Raw samples in milliseconds lie in `target/bench/SIZE.HOST.json`, one triple per run in that order.

Every run has to give the same two reports and the same lists of changes. Their SHA-256 covers the full native JSON, including the order, gaps, problems and shown places. The page must agree on every field. Seed 42 also has the digests of the original engine in [`run.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/bench/run.mjs), in case both hosts change together. The old digest check drops exactly the two new gap fields, `key` and `subjects`, after checking their values. The full current digest includes them.

For Python run `uv run --locked python -m bench.answers` after `make bench`. It times the same six rules on each loaded map and compares their findings and gaps with the native report. Each entry in `SIZE.python.json` is one judgement time in milliseconds.

The [benchmark notes](https://github.com/eddieland/loxodrome-rs/blob/main/bench/README.md) show how to sample native and WebAssembly functions and what the first profiles found. For the calls and lines in a rule, use the same map again.

```bash
make profile rule=tests/park/rules/slide_gap.py map=target/bench/large.json
```

## One look at a time

Whoever looks at a rule makes it slower. So [`measure.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/measure.rs) judges the map again for each question, and each look has a run of its own:

1. **How long is the whole map?** Runs without any look, at least five. All that is said in milliseconds comes from these.
2. **How long is each thing?** A clock around each judgement, in both orders, because whatever comes first pays for the start. The shortest time counts.
3. **Which function runs?** A clock ticks about every 200 microseconds, and at each tick the calls are written down. Its steps are uneven, so that they do not fall in with a loop of the rule.
4. **What is asked how often?** Each word is counted. For the ten slowest things it is also noted from which line.

The shares of the third run are then spread over the time of the first. So a line gets the time that it takes when nobody looks.

The report says apart what the author can do something about: the engine, measurements, the own code, the start, and what the engine does around the rule. To make machine code of the module happens once in a process, and is a number of its own.

## Back to the lines

The module for a profile is built with lines in it. How they get there differs:

| Language | Where the lines come from |
| --- | --- |
| Python and TypeScript | `lox-compile --lines` writes them as DWARF |
| Rust | The compiler writes them, and `lox-schema finish-lines` keeps them |

[`lines.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/lines.rs) reads DWARF.

A function that the author did not write counts for the line that called it. The report names it as a part of the language.

Such a module is never for a host. For Python and TypeScript the code is the same with lines and without. For Rust the lines need a build of their own, in the folder `target/lines`, or each change between the two would build everything anew.

## The same question again

The most common mistake is to ask the engine in a loop for something that does not change. So the profiler finds questions that were asked before in the same judgement. Two places can be the same and have two numbers, since each word that gives a place gives a new one. So [`look.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/look.rs) compares a place by how it was asked for, and not by its number. The test is `a_place_is_the_same_whatever_its_number`.

[`words.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/words.rs) says of each word whether it is a question, what it takes, and whether it goes through every position of a line. A new word of the engine has to be added there. The test `each_word_of_the_engine_is_explained` fails until it is.

## Growth

A rule can be quick on this map and very slow on one with longer lines. [`growth.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/growth.rs) puts the things into groups, each with twice as many positions as the last, and looks how the time grows. If twice as many take three times as long or more, and that fits well, the report says that each is compared with each. It says nothing if the map has too few sizes. So a map with lines of only one length shows no growth, and that is no proof that there is none.

## Hints

[`hints.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/hints.rs) writes `Try next`. A hint needs a number behind it, and at least 15 % of the time that it is about. What explains another one comes first: a loop that asks for a whole line each time also grows steeply, and to ask once mends both.

## What changed

Each run keeps its module and its report, and the next one compares itself with them. The two modules run in turns, so whatever else the computer does meets both. A difference counts only if it is larger than 5 %, larger than the noise, and has the same sign in each turn. With a report from another day there are no turns, so it has to be larger.

It also compares what the two say about the map. A rule that got faster and finds something else has not got faster.

## A cost that is the same everywhere

Milliseconds are another number each time. So `cost` in the JSON counts: steps of the module, questions to the engine, and positions counted for those questions, for each thing. A nearest search counts the full line even when a box lets it skip edges. This keeps the cost comparable across engine versions. These do not depend on the computer, so two editions of a rule can be compared by them. The first thing of a map is left out, because it also pays for the start. `ns` puts the three into one number with fixed weights. It is good for a comparison, and no time. The test is `a_cost_is_the_same_each_time_and_without_what_starts_a_module`.

The profiler charges the same extra steps as the native host for the positions and pieces of a profile. Look in the step count for that work. The positions column only knows about words given a thing or place directly. [Time one question and five](https://github.com/eddieland/loxodrome-rs/tree/main/bench/along) with `make bench-along`.

## In a page

[`profile.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/profile.mjs) does what a page allows. The clock of a browser can have steps that are longer than most judgements. When timing a thing on its own, it repeats the judgement until the shortest of three batches spans enough clock ticks. The first batch may also pay to project a line into the plane. The report gives the clock step in `clock_ms` and says how many things there is time for in one picture. It knows no functions and no lines. Those are in the tools of the browser, where each look leaves a mark.

## If you change it

`make test-profile` profiles one rule in each language and looks for the names of its author. [`looks.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/tests/looks.rs) has the cases with small modules. If a name in the JSON gets another meaning, `FORMAT` in [`lib.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/lib.rs) goes up.
