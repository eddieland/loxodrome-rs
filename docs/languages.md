# Which language should I write this rule in?

Start with **Python** for a rule that reads fields, follows links or measures a drawing. Choose **TypeScript** if your team already uses it and the rule fits the operations below. Choose **Rust** if the judgement needs a growing dictionary, recursion or a crate that runs in WebAssembly.

| In the rule | Python | TypeScript | Rust |
| --- | --- | --- | --- |
| Build a rule | [Python wheel](packages.md#wheels) | Checkout, Cargo, Node and npm | Checkout, Cargo and Wasm target |
| `for` and `while` | Both | Both, including `for…of` | Both |
| Transform a list | List comprehension | `map(x => …)` | Iterator, `map`, `collect` |
| Function in this file or in `words` | Both | Both at top level | Both |
| Own class | Clear refusal | Clear refusal | Struct and `impl` |
| Local function value | Vague refusal for a called lambda | Clear refusal for a local arrow | Closure |
| Catch an exception | Clear refusal | Clear refusal | `catch_unwind` built, panic stopped the rule |
| Build new text | Clear refusal for `+` | Clear refusal for `+` | `format!` |
| Dictionary | Clear refusal | Fixed table, clear refusal for `Map.get` | `BTreeMap` |
| Set membership | Clear refusal | `new Set([…]).has(x)` | `BTreeSet` |
| Recursive call | Clear refusal | Clear refusal | Works for a short countdown |
| Standard library | `from math import sqrt`, clear refusal for `sin` | `Math.sqrt`, clear refusal for `Math.sin` | `sqrt` and `sin` |
| Call a [custom measurement](geometry.md#measurements-for-all-three) | `sand` | `sand` | `sand` |
| Call an installed package | Vague refusal for `packaging.version` | Clear refusal for `typescript/path` | `itoa` |
| `lox check` | Runs examples as Python | Schema only | Schema only |
| `try` | `lox try` | `make try` | `make try` |
| [Watch](watch.md) | Examples and map changes | Same | Same |
| [Fuzz](fuzz.md) | Branches and source numbers | Same | Branches, no source numbers |
| [Explain](explain.md) a finding | `lox explain` | `make explain` | `make explain` |
| [Find](find.md) by `Swing.seats` | Locates the read | Locates the read | Locates the read |
| Browser editor | Compiled module | Compiled module | Compiled module |

## What compiles

These are tests of the code that measures, including helpers it calls. A clear refusal points to the source and names the restriction or a rewrite. Python’s “this cannot be called” gives no hint about lambdas. “The compiler was not given the file” can sound like a missing install even when Python imports the package.

All the Python variations passed their seven examples as Python. Run `lox try` early to check compilation too. Use a different name for each unpacked value, even `_`. A callback in [`emit`](../tests/park/rules/post_room.py) works even though a general lambda call fails. For an unknown value, [give no verdict](../tests/park/rules/chute_grade.py) and let the engine keep the reason.

Compiled Python refuses `sorted(key=…)`. In TypeScript keep helpers at the top level. Use pairs like `[post, width]` for records. To sort by width, sort the measurements with `toSorted` and a numeric comparator, then `find` the matching post. Check a possibly empty lookup for `undefined` before using it.

For checkout commands [set up make, uv and rustup](../CONTRIBUTING.md#build-and-test). TypeScript adds Node 22.15+ and `npm ci`. Its reader feeds the same compiler as Python. The [npm package](packages.md#javascript) runs modules. For Rust register the file in [`rules!`](../example/playground/lib.rs) and use the checkout’s [`rule` profile](../Cargo.toml) for checked overflow. Build new [measurements](../tests/park/measures/lib.rs) in Rust once for all three.

## One measurement in three languages

How much beam does each seat get? The [swing rule](../example/playground/rules) skips zero seats. Its helper lives in another file.

| Helper | Measurement | Return from the rule |
| --- | --- | --- |
| [Python](../example/playground/words.py) | `swing.length() / swing.seats` | `return Measured(room(swing))` |
| [TypeScript](../example/playground/words.ts) | `swing.length().dividedBy(swing.seats)` | `return room(swing);` |
| [Rust](../example/playground/words.rs) | `Ok(swing.length() / swing.seats()?)` | `Ok(measured(room(swing)?))` |

TypeScript needs methods like `.plus()` and `.dividedBy()` in place of quantity operators. Use `a.equals(b)` for equality. Rust’s `?` passes on a missing reading from a `Result`. Use `Option` for a known absence. [More spellings](../RULES.md#the-words).

### When porting

At a minimum of 3, rounding 2.5 in the rule can change a finding into a pass. Python gives 2, TypeScript and Rust give 3. Prefer returning a quantity for the engine to compare. [Check the translations](../tests/random_rules/README.md) with `make test-random-rules`.

<details>
<summary>Rounding, division, overflow and missing entries</summary>

| | Python | TypeScript | Rust |
| --- | --- | --- | --- |
| Whole numbers | Plain Python integers have no fixed bound. Compiled rules stop on signed 64-bit overflow. | JavaScript represents every integer through ±2⁵³. Beyond that it skips some. Compiled integer operations stop on signed 64-bit overflow. | The rule build checks `i64` overflow and stops the rule. |
| Round 2.5 and −2.5 | Ties to even, 2 and −2 | Ties up, 3 and −2 | Ties away from zero, 3 and −3 |
| Remainder of −7 by 3 | `-7 % 3` is 2 | Refused. Write `a - b * Math.floor(a / b)`, which is 2 | `-7 % 3` is -1, `rem_euclid` gives 2 |
| 5 divided by 2 | `/` gives 2.5, `//` 2 | `/` gives 2.5, and wants `Math.round(…)` where a whole number goes | `/` gives 2 |
| A negative count divided | `-3 // 2` is -2, rounded down | `Math.trunc(-3 / 2)` is -1, towards zero. `Math.floor(-3 / 2)` is -2 | `-3 / 2` is -1 for integers. `(-3_i64).div_euclid(2)` is -2 |
| Divided by zero | No verdict | No verdict in a compiled rule | `divide(a, b, post)?` gives no verdict. Plain integer division panics and floating point can give infinity or NaN |
| Out of bounds | Stops the rule | `list[0]` is `undefined`. An empty lookup with `!` stops the rule. Use `!` only after an index, `at` or `find` | Indexing stops the rule. `.first()` gives an `Option` |
| "It has none" | `None` | `null`. Only what looks in a list gives `undefined`, including `list[0]`, `find`, `at` | `None` |
| The same length, the same thing | `==` | `a.equals(b)`. `===` is refused | `==` |

</details>

## Trying an edit

`lox check` can exit successfully with **zero rules** in a Rust or TypeScript folder. Use `make try rule=example/playground/rules/swing_room.ts` or give the `.rs` file. It builds, checks examples and tries the map. All three report branch coverage. Only Python and TypeScript gave `fuzz` a number from the source to vary. After a drag, `lox watch FILE --once` reported the same new finding in each language, 1048 mm at `by-the-oak`.

With matching filenames `lox find` takes Wasm first, then Python, Rust and TypeScript. For `explain`, select a file explicitly. All three traced `swing.room/by-the-gate` to the seat count and the length in the helper. Rust can inline a call.

In the [playground editor](../page/index.html) the language menu switches compiled modules. Drag a beam end to judge again. Run `make test-page` with Chromium and Playwright to repeat it.

## What stays the same

One [schema](../example/playground/schema.toml) supplies the types. Each rule returns a reading. The engine applies the same [settings](../example/playground/rules/swing_room.toml), including the 1200 mm minimum and 900 mm exception for toddlers. On the [playground map](../example/data/playground.json) all three gave two passes, one finding and a gap at `new-one`. Missing seat counts never prove a pass. The [busy profile](../example/data/busy.toml) raised the default to 1300 mm and put two findings under `tried`.

Keep the exact modules with their layout. Rebuild together after changing the schema. [`lox replay run.lox`](keep.md) checked each saved report in an empty directory, including the recorded passes. The archive carries the map, settings, profile and compiled modules. The source and module digests differ by language.

## Repeat the comparison

From a prepared checkout run `uv run --locked python -m bench.language_cases` to [repeat the probes](../bench/language_cases.py). The script edits a private copy of the swing rule and prints the refusals. Use trusted sources. The tools import code and Ruff can edit it.
