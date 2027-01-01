# Rust and TypeScript

Choose the [Rust](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_clear.rs) or [TypeScript](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_clear.ts) version of `post.clear`. Both use generated types for posts and frames. Both produce a module the same host can run. [[A tour]] builds it. Here is how each toolchain gets there. [RULES.md](https://github.com/eddieland/loxodrome-rs/blob/main/RULES.md#the-words) has the rule vocabulary.

## Rebuilding a folder

In a checkout, `make modules use=example/playground` builds the folder in one
process. `make judge` can use the same modules. When several files share a
stem the choice is Python, then Rust, then TypeScript. Use `make module
rule=example/playground/rules/swing_room.ts` to choose one file.

The key includes the language, build mode, rule, settings, schema, budgets,
measurement modules, build recipes, locks, tools and shared crates. Cargo and
TypeScript list the files they read, also those outside the folder and the
settings that `tsconfig.json` extends. Each listed file counts, whatever its name.
Only the other rules in `rules!` can stay out. One of them counts if the rule or
any shared file names it, or if it has an `impl`, an unknown macro or an attribute
that could change code elsewhere.

It also takes Cargo's merged settings, with those in your home and in the folders
above, the programs they name, and the variables that begin with `CARGO`, `RUSTC`,
`RUSTFLAGS` or `RUSTUP_TOOLCHAIN`. Other variables count when the compiler lists
them for `env!`, or when a build script printed `cargo::rerun-if-env-changed` for
them. The name can be computed.

What the builder cannot know leads to a build each time. That is a missing list,
a listed folder, a tool that does not answer, or a build script that did not
declare `LOX_KINDS`. So is a script that uses `std::env` and declares no other
variable. With `build.target` in a Cargo setting the lists go elsewhere, so each
run builds.

An edit can come and go while a build runs. So the builder compares the change
time of each input, which no program can set back, and asks you to try again.
Two commands at once wait for each other. `.cargo/config.toml` makes Cargo
compare contents too, because a restored timestamp hid an edit from it.

Cargo still takes only the time for files that a `build.rs` reads. An older file
put there with `cp -p` looks unchanged to it. `LOX_KINDS` holds the contents of
those files, and a `build.rs` that declares it runs again. So copy the playground’s
`build.rs` when adding a crate. Name each file it reads with
`cargo::rerun-if-changed` and each variable with `cargo::rerun-if-env-changed`.
Cargo and `lox` both miss what a script declares only in part. A rule that the
script reads counts for all rules of the crate. Without `LOX_KINDS` neither `lox`
nor `make` can tell that a file is older. Then `touch` the file.

Keep these local files in a trusted checkout.

## Rust

The `rust/` library supplies things, places, quantities, limits and examples. The kinds of a schema are printed by `build.rs` of the crate that has the rules. Each kind wraps a number in its own type. The compiled rule works with the numbers.

`Known<T>` is a `Result`. An error explains why the value is unknown. Use `?` to pass the reason back. Continuing without a value takes an explicit choice.

Use `divide(a, b, thing)?`, `square_root(a, thing)?` and `logarithm(a, thing)?` to get an `arithmetic` gap for a zero divisor, negative square-root input or nonpositive logarithm input. The helpers take `f64` values. For a whole count, use `checked_round(value, thing)?`. It gives an `arithmetic` gap for NaN or infinity. The cast in `value.round() as i64` silently turns NaN into zero.

**A crate with rules is built twice.** As a program for your computer it prints what a rule says about itself, with its examples. As a module it judges. To print from the module would need a way to write text in each module, only for the build. A stamp ties the builds together. See [[Modules]]. In the program each word of the engine panics, so a rule cannot measure while it says what it is.

One module holds one rule. The macro `loxodrome_rules::rules!` lists all of a crate, and the variable `RULE` picks one of them when the module is built. So a crate can have many rules, and each module has only its own.

The `rule` build profile in [Cargo.toml](https://github.com/eddieland/loxodrome-rs/blob/main/Cargo.toml) keeps integer overflow checks on. A usual release build leaves that check out, and a count that runs over would be a wrong verdict. A workspace of your own needs the same profile.

If a rule panics, the library leaves the line and the text where the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-module-has) says. Rust sets no budget of its own. Only the host has one.

## TypeScript

TypeScript shares a code generator with the [[Python Compiler]]. The module runs without a JavaScript interpreter. [build.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/build.mjs) handles the first three steps for a rule and its imports.

1. [`project.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/project.mjs) checks types and then runs the extra checks that [`lint.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/lint.mjs) defines.
2. [`said.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/said.mjs) runs the file in Node and writes down what the rule says about itself, with its examples. Calling an engine word there stops the build. The child process has a 10-second timeout and a 512 MiB limit on V8's old space.
3. [`read.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/typescript/read.mjs) asks TypeScript what each name and type is that `judge` reaches, and writes the tree that the same rule would have in Python.
4. `lox-schema fill` puts in what stands beside the rule, such as the number of the limit.
5. `lox-compile` reads the tree with [`tree.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/tree.rs) and writes the module.

The reader aims to preserve JavaScript behaviour. A refusal at build time suggests a rewrite. Whole-number operations keep integer precision beyond 2⁵³ and stop on overflow of a signed 64-bit integer. A zero divisor or a negative argument to `Math.sqrt` gives the current judgement an `arithmetic` gap. Use `squareRoot(value, thing)` and `logarithm(value, thing)` to check domains in both compiled rules and the Node.js reference. A rule that reports an infinite or NaN measurement stops.

[`tests/typescript.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/typescript.mjs) checks this promise. It judges each piece of code in [`snippets.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/snippets.mjs) as a module and in Node, with the same engine, and compares. A new word needs a piece there, and so does a new refusal.

**A constant at the top of a file goes into the module as it is written.** So nothing may change it while the file is read. `said.mjs` freezes the lists, tables and sets of all constants, and whatever changes one stops the build.

### What the check adds to the types

Take two separately constructed lengths of 3 m. The expression `a === b` compares object identity, so these compare unequal. Write `a.equals(b)`. TypeScript accepts the identity test. `lint.mjs` checks the types of the operands and refuses it.

The same problem can hide in `switch`, `includes` or a `Set` of things. Other checks catch an always-true condition, `sort()` without a comparator and a top-level `let` that could outlive a judgement.

Add a lint when a mistake can run silently and change an answer. [`tests/mistakes`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/mistakes/objects.ts) has one of each kind.

A module imports only the measurements that `judge` reaches, as from the other languages.

### What would break it

**Another version of TypeScript.** `read.mjs` asks its checker for types, by an interface that is not promised to stay. Run `make test-typescript` after an upgrade. Use `make test-random-rules` for generated combinations that Node, Python and compiled modules judge on the same map.

## Along a line

The [park rule](https://github.com/eddieland/loxodrome-rs/tree/main/tests/park/rules) called `post_passage` shows both places of the least gap. Rust takes each side through the trait `Side` and fills in the four fields of a `Reading` at once. TypeScript gets the fields as the rule asks for them. Its `read.mjs` translates the names, including `heightAbove` and `shareBelow`, to the ones the [[Python Compiler]] knows. Both libraries ask the engine to walk the banks. See [[Along a line]].

Choose `nearest_gap` or `paired_gap` in Rust, `nearestGap` or `pairedGap` in TypeScript. The first compares every place with the closest on the other bank. The second pairs equal fractions of the lengths. Both support `first` for a required length and `up_to` (`upTo`) to accept less. Write an 850 mm threshold as `mm(850.0)` in Rust and `mm(850)` in TypeScript.

A check on a local variable holds through a loop when every reassignment gives it a value. After `if (widest === undefined) return null`, a loop over `widths` can compare `one[0]` with `widest[0]` and set `widest = one`. A lookup such as `widths[i]` can give `undefined` again. Check the result before keeping it.

## One more language

The engine asks for nothing but the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md). For a language that people write rules in, you need four things.

- a printer for the kinds in `schema/`,
- a library with things, places, quantities, limits and examples,
- a way to print what a rule says about itself,
- the same rules of `tests/park` once more, compared with the others by `make test-native`.
