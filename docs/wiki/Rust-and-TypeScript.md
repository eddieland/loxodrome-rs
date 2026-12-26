# Rust and TypeScript

For Rust the compiler is one that others make, and for TypeScript it is [[the one for Python|Python Compiler]]. What is needed for both is a library and the printed kinds. How a rule looks in each is in [AGENTS.md](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md#the-words).

## Rust

The crate `rust/` is the library: things, places, quantities, limits and examples. The kinds of a schema are printed by `build.rs` of the crate that has the rules. A kind is a number with a type of its own, so nothing of it is left when the module runs.

**Not known is an error that `?` hands on.** `Known<T>` is a `Result`, and its error is the reason. To go on without a value, a rule has to write that down, and a reader sees it.

**A crate with rules is built twice.** As a program for your computer it prints what a rule says about itself, with its examples. As a module it judges. To print from the module would need a way to write text in each module, only for the build. A stamp keeps the two together: see [[Modules]]. In the program each word of the engine panics, so a rule cannot measure while it says what it is.

One module holds one rule. The macro `loxodrome_rules::rules!` lists all of a crate, and the variable `RULE` picks one of them when the module is built. So a crate can have many rules, and each module has only its own.

**The profile `rule` in [`Cargo.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/Cargo.toml) is part of a sound rule.** It keeps the check of whole numbers that no longer fit. A usual release build leaves that check out, and a count that runs over would be a wrong verdict. A workspace of your own needs the same profile.

If a rule panics, the library leaves the line and the text where the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-module-has) says. Rust sets no budget of its own. Only the host has one.

## TypeScript

A rule in TypeScript goes through the compiler for rules in Python, and no interpreter comes with it. So it has the same instructions, budgets and lines, and a module is as small. One command does the first three steps, [`build.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/build.mjs), for one rule and the files that it imports:

1. [`project.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/project.mjs) checks the types, and then what [`lint.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/lint.mjs) knows.
2. [`said.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/said.mjs) runs the file in Node and writes down what the rule says about itself, with its examples. Nothing judges there: a word of the engine stops it. It has 10 seconds and 512 MB.
3. [`read.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/read.mjs) asks TypeScript what each name and type is that `judge` reaches, and writes the tree that the same rule would have in Python.
4. `lox-schema fill` puts in what stands beside the rule, such as the number of the limit.
5. `lox-compile` reads the tree with [`tree.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/tree.rs) and writes the module.

**The compiler checks arithmetic.** Whole numbers stay exact beyond 2⁵³, and stop the rule beyond 2⁶³. A zero divisor or a negative argument to `Math.sqrt` gives the current judgement an `arithmetic` gap. An invalid result such as an unexplained `Infinity` or `NaN` still stops the rule. In Rust use `divide(a, b, thing)?` and `square_root(a, thing)?` for checked arithmetic. A panic still stops the rule. See [answers and examples](../../AGENTS.md).

[`tests/typescript.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/typescript.mjs) holds that promise: it judges each piece of code in [`snippets.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/snippets.mjs) as a module and in Node, with the same engine, and compares. A new word needs a piece there, and so does a new refusal.

**A constant at the top of a file goes into the module as it is written.** So nothing may change it while the file is read. `said.mjs` freezes the lists, tables and sets of all constants, and whatever changes one stops the build.

### What the check adds to the types

Two lengths are two objects, so `a === b` is never true, also if both are 3 m. The types allow it, because each of them can be compared with itself. `lint.mjs` asks the checker what each side is, and refuses it. The same mistake has other forms, and it refuses those too: `switch` on a quantity, `includes`, a `Set` of things. It also refuses a condition that is always true, `sort()` without a function, and a `let` at the top of a file, because that would outlive a judgement.

Each of these runs without an error and gives a wrong answer. That is the measure for a new one: a mistake that stops the rule needs no lint. [`tests/mistakes`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/mistakes/objects.ts) has one of each kind.

A module imports only the measurements that `judge` reaches, as from the other languages.

### What would break it

**Another version of TypeScript.** `read.mjs` asks its checker for types, by an interface that is not promised to stay. After a change run `make test-typescript`: it takes seconds.

## Along a line

The [park rule](https://github.com/eddieland/loxodrome-rs/tree/main/tests/park/rules) called `post_passage` shows both places of the least gap. Rust takes each side through the trait `Side` and fills in the four fields of a `Reading` at once. TypeScript gets the fields as the rule asks for them. Its `read.mjs` translates the names, including `heightAbove` and `shareBelow`, to the ones the [[Python Compiler]] knows. Both libraries ask the [[Engine]] to walk the banks.

Choose `nearest_gap` or `paired_gap` in Rust, `nearestGap` or `pairedGap` in TypeScript. The first compares every place with the closest on the other bank. The second pairs equal fractions of the lengths. Both support `first` for a required length and `up_to` (`upTo`) to accept less. Write an 850 mm threshold as `mm(850.0)` in Rust and `mm(850)` in TypeScript.

## One more language

The engine asks for nothing but the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md). For a language that people write rules in, you need these four:

- a printer for the kinds in `schema/`,
- a library with things, places, quantities, limits and examples,
- a way to print what a rule says about itself,
- the same rules of `tests/park` once more, compared with the others by `make test-native`.
