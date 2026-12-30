# Which language should I write this rule in?

Start with **Python** for field checks, links and geometry, especially if you edit many rules together. Choose **TypeScript** if your team knows it and the rule fits the operations below. Use **Rust** if you need a growing dictionary, recursion or a crate that runs in WebAssembly.

| Writing and running a rule | Python | TypeScript | Rust |
| --- | --- | --- | --- |
| Judge ten compiled rules natively (original / review) | 80 / 130 ms | 70 / 170 ms | 60 / 140 ms |
| Judge the same modules in Chromium | 160 ms | 150 ms | 140 ms |
| Native fuel, million steps | 612.7 | 623.1 | 642.0 |
| Native peak RSS | 55.9 MiB | 55.8 MiB | 58.4 MiB |
| Page memory for ten rules | 640 KiB | 640 KiB | 11,520 KiB |
| Ten modules, uncompressed bytes | 46,596 | 45,634 | 335,783 |
| Run the functions as Python | 220 ms, 133.2 MiB peak RSS | — | — |
| First build of one rule | 0.54 s | 1.19 s | 2.69 s |
| Rebuild after a text edit | 0.56 s | 1.36 s | 2.47 s |
| Rebuild 100 unchanged rules | 0.9–2.4 s, all reused | 89–147.5 s, all rebuilt | 166–169.7 s, all rebuilt |
| Build tools | [Python wheel](packages.md#wheels) | Checkout, Cargo, Node and npm | Checkout, Cargo and Wasm target |
| `for` and `while` | Both | Both, including `for…of` | Both |
| Transform a list | List comprehension | `map(x => …)` | Iterator, `map`, `collect` |
| Helper here or in `words` | Both | Both at top level | Both |
| Own class | Clear refusal | Clear refusal | Struct and `impl` |
| Local function value | Vague refusal for a called lambda | Clear refusal for a local arrow | Closure |
| Catch an exception | Clear refusal | Clear refusal | `catch_unwind` built, panic stopped the rule |
| Text | Compare choices, clear refusal for `+` | Compare choices, clear refusal for `+` | `format!` |
| Dictionary | Clear refusal | Fixed table, clear refusal for `Map.get` | `BTreeMap` |
| Set membership | Clear refusal | `new Set([…]).has(x)` | `BTreeSet` |
| Recursive call | Clear refusal | Clear refusal | Works for a short countdown |
| Standard library | `from math import sqrt`, clear refusal for `sin` | `Math.sqrt`, clear refusal for `Math.sin` | `sqrt` and `sin` |
| Call a [custom measurement](geometry.md#measurements-for-all-three) | `sand` | `sand` | `sand` |
| Call an installed package | Vague refusal for `packaging.version` | Clear refusal for `typescript/path` | `itoa` |
| `lox check` | Checks types, compiles and runs examples in Python and WebAssembly | Schema only | Schema only |
| `try` | `lox try` | `make try` | `make try` |
| [Watch](watch.md) | Examples and map changes | Same | Same |
| [Fuzz](fuzz.md) | Branches and source numbers | Same | Branches, no source numbers |
| [Explain](explain.md) a finding | `lox explain` | `make explain` | `make explain` |
| [Find](find.md) by `Swing.seats` | Locates the read | Locates the read | Locates the read |
| Browser editor | Compiled module | Compiled module | Compiled module |

## What the timings cover

The original run used a Linux x86-64 cloud machine with an Intel Xeon Platinum 8573C, a four-CPU quota and 16 GiB. Times are medians of five. Judging times are rounded to the nearest 10 ms. The ranges for 100 unchanged rules span the original and review medians. The [6,144 things](../bench/maps.mjs) gave 5,045 findings, 1,180 gaps and 5,858 passes in every run.

**The compiled rules take about the same time to judge.** The order changes from run to run. Python reused all 100 unchanged modules. TypeScript and Rust each rebuilt every one. Searches, drawings and the number of findings can change the timings.

<details>
<summary>Rules, clocks and build conditions</summary>

- Loxodrome `954d37f`, Rust nightly 2026-12-26, CPython 3.12.14, Node 24.22.3, Chromium 156. Judging and single-rule builds used CPUs 0–1.
- Seed 42, 1,024 groups. The [park rules](../tests/park/rules) were `net_tested`, `pit_size`, `pit_sides`, `post_clear`, `post_load`, `post_near`, `chute_ends`, `chute_enters`, `chute_grade` and `chute_steep`.
- Each fresh host or tab started with an open map and timed through report assembly with pass recording. Loading, examples, writing JSON and drawing were outside the clock. The native release host used one worker and LTO off. Fuel counts work in that host. Peak RSS covers the process including setup. Page memory sums only the ten WebAssembly buffers.
- An untimed build of `swing.room` warmed the tools and dependencies. Before each timed pair the driver cleared the rule output. It built a copy with a fresh ID (`swing.a0` through `swing.a4`), then rebuilt it after a description edit.
- The driver separately timed rebuilding a folder of 100 distinct IDs doing the same work. Rust declarations share judge and example functions. Other builds shared the machine during the original folder runs.

</details>

## What compiles

The table tests code reached from the judgement. Examples can use more of the language. A clear refusal identifies the source and the restriction or a rewrite. Python’s “this cannot be called” gives no hint about lambdas. “The compiler was not given the file” can sound like a missing install even when Python imports the package.

All 15 Python variations passed their examples as Python. Run `lox check` early to check compilation too. Give each unpacked value a distinct name, even `_`. A callback in [`emit`](../tests/park/rules/post_room.py) works even though a general lambda call fails. To decline a comparison, [give a reason](../tests/park/rules/chute_grade.py).

**In compiled Python**, use `items.count(x)` for comparable entries and `items += more` for a named list and a compatible list. Both names still see the result if they refer to the same list. Use `x**2` for an integer square. For floats write the multiplication explicitly and add in a loop. See [what can change the last bit](wiki/Python-Compiler.md#python-expressions-in-a-port).

Compiled Python refuses `sorted(key=…)`. In TypeScript use pairs like `[post, width]` for records. For pace with ties by id, use [`in_order(walk.beside, lambda w: w.pace)`](../RULES.md#first-by-id) in Python or `inOrder(walk.beside, w => w.pace)` in TypeScript. Check a possibly empty lookup for `undefined` before using it.

For checkout commands [set up make, uv and rustup](../CONTRIBUTING.md#build-and-test). TypeScript adds Node 22.15+ and `npm ci`. Its reader feeds the same compiler as Python. The [npm package](packages.md#javascript) runs modules. For Rust register the file in [`rules!`](../example/playground/lib.rs) and use the checkout’s [`rule` profile](../Cargo.toml) for checked overflow. Build new [measurement modules](../tests/park/measures/lib.rs) in Rust once for all three.

## One measurement in three languages

How much beam does each seat get? The [swing rule](../example/playground/rules) skips zero seats. Its helper lives in another file.

| Helper | Measurement | Return from the rule |
| --- | --- | --- |
| [Python](../example/playground/words.py) | `swing.length() / swing.seats` | `return Measured(room(swing))` |
| [TypeScript](../example/playground/words.ts) | `swing.length().dividedBy(swing.seats)` | `return room(swing);` |
| [Rust](../example/playground/words.rs) | `Ok(swing.length() / swing.seats()?)` | `Ok(measured(room(swing)?))` |

TypeScript needs methods like `.plus()` and `.dividedBy()` in place of quantity operators. Use `a.equals(b)` for equality. Rust’s `?` passes on a missing reading from a `Result`. Use `Option` for a known absence. [More spellings](../RULES.md#the-words).

### When porting

For a minimum of 3, rounding 2.5 in the rule gives a finding in Python (2) and a pass in TypeScript and Rust (3). Prefer returning a quantity for the engine to compare. [Check the translations](../tests/random_rules/README.md) with `make test-random-rules`.

<details>
<summary>Rounding, division, overflow and missing entries</summary>

| | Python | TypeScript | Rust |
| --- | --- | --- | --- |
| Integer overflow | Unbounded in Python, stops at signed 64-bit overflow when compiled | JS skips integers beyond ±2⁵³, compiled integer operations stop on signed 64-bit overflow | Checked `i64`, stops the rule |
| Round 2.5 and −2.5 | Ties to even, 2 and −2 | Ties up, 3 and −2 | Ties away from zero, 3 and −3 |
| `-7 % 3` | 2 | Refused. Use `a - b * Math.floor(a / b)` for 2 | −1, `rem_euclid` gives 2 |
| Divide counts 5 and 2 | `/` gives 2.5, `//` gives 2 | `/` gives 2.5. Round explicitly for a count | `/` gives 2 |
| Divide −3 by 2 | `//` gives −2 | `Math.trunc` gives −1, `Math.floor` gives −2 | Integer `/` gives −1, `div_euclid` gives −2 |
| Divide by zero | No verdict | No verdict when compiled | Use `divide(a, b, post)?` for no verdict. Integer division panics, floats can give infinity or NaN |
| Empty list | Indexing stops the rule | Index, `at` or `find` can give `undefined`. Asserting presence with `!` stops the rule | Indexing stops the rule, `.first()` gives an `Option` |
| Known absence | `None` | `null` | `None` |
| Equal lengths | `==` | `a.equals(b)`. Identity with `===` is refused | `==` |

</details>

## Trying an edit

`lox check` can exit successfully with **zero rules** in a Rust or TypeScript folder. Use `make try rule=example/playground/rules/swing_room.ts` or give the `.rs` file. It builds, checks examples, reports branch coverage and tries the map. Only Python and TypeScript gave `fuzz` a number from the source to vary.

With matching filenames `lox find` takes Wasm first, then Python, Rust and TypeScript. For `explain`, select a file explicitly. All three traced `swing.room/by-the-gate` to the seat count and the length in the helper. Rust can inline a call.

In the [playground editor](../page/index.html) the language menu switches compiled modules. Run [`make test-page`](../tests/page.mjs) to save the map after a drag. On that map, `lox watch FILE --once --map target/dragged.json` reported the same new finding in each language, 1048 mm at `by-the-oak`.

## What stays the same

One [schema](../example/playground/schema.toml) supplies the types. Each rule returns a reading. The engine applies the same [settings](../example/playground/rules/swing_room.toml), including the 1200 mm minimum and 900 mm exception for toddlers. On the [playground map](../example/data/playground.json) all three gave two passes, one finding and a gap at `new-one`. Missing seat counts never prove a pass. The [busy profile](../example/data/busy.toml) raised the default to 1300 mm and put two findings under `tried`.

Keep the exact modules with their layout. Rebuild together after changing the schema. [`lox replay run.lox`](keep.md) checked each saved report in an empty directory, including the recorded passes. The archive carries the map, settings, profile and compiled modules. The source and module digests differ by language.

## Repeat the comparison

In a clean, trusted Linux checkout with [the build tools](../CONTRIBUTING.md#build-and-test), Playwright available to Node and Chromium on PATH, run the [driver](../bench/languages.py). Source commands import code and Ruff can edit it.

```sh
uv sync --locked
npm ci
CHROMIUM=$(command -v chromium) uv run --locked python -m bench.languages
```

The full run can take an hour. Append `prepare` then rerun with `judge` for just the [timings](../bench/languages.mjs), or use `single` for one-rule builds. Run [compiler and command probes](../bench/language_cases.py) alone with `uv run --locked python -m bench.language_cases`.
