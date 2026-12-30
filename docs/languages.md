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

## What compiles

These are tests of the code that measures, including helpers it calls. A clear refusal points to the source and names the restriction or a rewrite. Python’s “this cannot be called” gives no hint about lambdas. “The compiler was not given the file” can sound like a missing install even when Python imports the package.

All the Python variations passed their seven examples as Python. Run `lox try` early to check compilation too. Use a different name for each unpacked value, even `_`. A callback in [`emit`](../tests/park/rules/post_room.py) works even though a general lambda call fails. For an unknown value, [give no verdict](../tests/park/rules/chute_grade.py) and let the engine keep the reason.

In TypeScript keep helpers at the top level. Use pairs like `[post, width]` for records. To sort by width, sort the measurements with `toSorted` and a numeric comparator, then `find` the matching post. Check a possibly empty lookup for `undefined` before using it.

For checkout commands [set up make, uv and rustup](../CONTRIBUTING.md#build-and-test). TypeScript adds Node 22.15+ and `npm ci`. Its reader feeds the same compiler as Python. The [npm package](packages.md#javascript) runs modules. For Rust register the file in [`rules!`](../example/playground/lib.rs) and use the checkout’s [`rule` profile](../Cargo.toml) for checked overflow. Build new [measurements](../tests/park/measures/lib.rs) in Rust once for all three.

From a prepared checkout run `uv run --locked python -m bench.language_cases` to [repeat the probes](../bench/language_cases.py). The script edits a private copy of the swing rule and prints the refusals. Use trusted sources. The tools import code and Ruff can edit it.
