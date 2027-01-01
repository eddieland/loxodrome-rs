# Does translation change a measurement?

Run `make test-random-rules` from the repository root. It uses the same dependencies as `make test-native`, which includes it. CI gives the comparison command two minutes after the common builds. Seeds 0 through 47 give 44 programs in all three languages and four checks of refusal messages.

For a longer run, or just one case, use

```sh
make test-random-rules seed=48 count=1000
make test-random-rules seed=31
```

After the build, `node tests/random_rules/run.mjs 48 1000` does the same comparisons. A seed always starts a fresh random stream. The seed selects a family, then the generator chooses the operations, constants, limits and coordinates. Look in `target/random_rules/park/rules/seed31.*` for the sources, settings, compiler inputs and modules.

## What each check sees

- The [generator](generate.mjs) builds a small description. Integer programs compose assignments, branches, loops, list operations and expressions. The [printers](print.mjs) also write rules for lengths, optional heights, linked things, searches and multiple measurements. The same description gives one file per language.
- The park supplies slides with one through four posts for tests against one through three. Every filter sees a negative and a positive input. A separate null and an omitted property cannot prevent those paths from running. A linked post with unknown age comes after a match and also after a miss. An eager list and a short-circuiting search must read different amounts. Wet and dry chutes have known heights and linked depths. Other rows lack a height, a flag, a depth or a target. A post has its own frame and two other frames nearby. Another search emits before a missing link makes the entire call a gap.
- [The build](build.mjs) checks the actual files with strict mypy, the TypeScript project checker and rustc. It uses the locked Rust library, `loxodrome_rules::rules!` and `lox-schema finish`. The checked-piece host requires examples. [Small examples calculated separately](examples.mjs) go in the common rule metadata before building the modules.
- [Plain Python](oracle.py) and [Node](../reference.mjs) execute the generated functions against the park. [The comparison](compare.mjs) checks each translation against its own source, compares across languages and runs each module through cut, work and join with replies reversed. It compares the full reports, including the exact passing keys, ordered subjects, measurements, limits, primary and shown places, gap reasons and counts. A stopped rule fails. One threshold exposes every reading, including negatives, and the other tests ordinary limit decisions.
- The [language differences](../../docs/languages.md#when-porting) have exact expectations. With a positive divisor, Rust `div_euclid` and TypeScript `Math.floor` implement Python `//`. Shared rounding uses odd divisors. Separate cases exercise positive and negative halves and division towards zero. For these we predict each language’s measurement and whether it crosses the limit. No field is dropped.
- The two negative tests are valid source programs. Python `sorted(key=abs)` and TypeScript `%` must be refused with a source position and a specific alternative. A type error, crash or new rejection of a supported rule fails the run.

Before the seeds, `node tests/random_rules/run.mjs --recorded` compares [each constructor of the first release](recorded.mjs) on a recorded number in a rule of its style, just beside the base unit to which it rounds and on both sides of an exact limit.

## A difference

The runner prints the seed, language, comparison and diff, and saves the description with its park. To reduce a failure and replay the result, substitute its seed and a short name.

```sh
node tests/random_rules/run.mjs --shrink 12 changed_helper
node tests/random_rules/run.mjs --replay tests/random_rules/changed_helper.case.json
```

The reducer deletes rows, optional fields, statements and expression nodes and simplifies constants. It keeps changes that reproduce the failure at the same comparison and field. It stops at a local minimum and writes a new `*.case.json` beside the runner. The default run replays each named regression before the fixed seeds. Replay allows a reduced park to omit the other branch witnesses. Only replay files you trust, since the test executes code from them. The generated files under `target/` are disposable.

## What is outside the generator

It does not attempt arbitrary source text, invalid types, custom kinds or measurements, recursion, classes, dictionaries (see [the test of filled dicts](../test_filled_dicts.py)), nested or unbounded loops, arbitrary aliasing or mutation, string construction, or asynchronous code. Python comprehensions have one generator. TypeScript uses a subset of array methods and top-level functions. Rust covers only the shared operations. It omits extreme integers, non-finite floats, zero divisors, invalid indices, resource limits, complex geometry and profile exception combinations. The maps are small and the workers receive every piece. Handwritten tests still cover these other concerns.
