# Python compiler

The crate `compiler/` with the program `lox-compile`. It makes a module from the same file that also runs as plain Python. The file does not change for that. Rules in TypeScript go through it too, after a reader of their own, and Rust has a compiler of others: see [[Rust and TypeScript]].

## Why there is one

A module needs a language that can become WebAssembly without a runtime of many megabytes. Python has none, and most of Python is not needed to measure a swing. So the compiler knows a part of the language that is large enough for rules, and refuses the rest with the line and with what to write instead.

**It gives what Python gives, or it stops.** That is the one promise, and the rest follows from it. Where the two could come to another value, the compiler refuses the code. An example is `sum` over floats: some versions of Python add them in another way than others and get other last digits. So the compiler asks for a loop.

## The way of a file

| Step | Where | What it does |
| --- | --- | --- |
| Read | [`lex.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/lex.rs), [`parse.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/parse.rs) | A tree of the file, with a line and a column at each part |
| Names | [`world.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/world.rs) | What each name means, over the rule, its words and the kinds of the schema |
| The rule | [`declare.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/declare.rs) | What `@rule(…)` says |
| Types and code | [`check.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/check.rs) | A type for each expression, and its instructions |
| Bytes | [`module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/module.rs) | The module, with its imports and its section |

Types and code come in one pass. When the type of an expression is known, there is nothing left to find out about it. The pass begins at the rule and goes only where the rule leads. So a word that the rule does not call can have a mistake in its types and stops nobody. The same holds for a function that it cannot read. But what Python runs while it loads the file has to be readable: a `try` at the top is refused.

The compiler has no kind of the playground in it, and no quantity but the length. It reads `kinds.py` like any other file. A schema of your own needs no change here.

**The compiler never runs Python.** But one thing has to be the same in both: what the rule says about itself. So `lox said` loads the file as Python and writes that down, and the compiler gets the text beside the source. It reads id, version, kind, link, limit and reach once more from the source, and refuses the rule if they differ. That finds a rule that works out its version while it is loaded, and an old text beside a new file if one of these six changed. It does not notice old examples, so run `lox said` first, as `make` does.

## What it refuses

There is a message for each case, with what to write instead. They stand in the code beside the test for the case. The groups are:

- **A name used twice in one unpacking**. Python keeps the last value, but the compiler takes a tuple off the stack in reverse order. Write `first, last = pair`. Even `_` is an ordinary name, also inside a loop, a comprehension or a `lambda`.
- **What keeps something**: `global`, or a function that changes a value at the top of the file. A module can be asked in any order, so nothing may be kept.
- **What hides a missing value**: `try`. A value that nobody knows ends the rule by itself. Whoever catches that makes a pass of it.
- **What is true or false only by custom**: a quantity or a list as a condition. Whether zero counts as missing, the author has to write.
- **What has no order**: a set, or one thing that is smaller than another.
- **What a rule does not need**: dictionaries, powers, decorators, functions in functions, files, imports with a star.

A mistake of the author gets the same care. If a name is not there, the message names the nearest one that is. A quantity that is added to a plain number gets the unit to write.

## What a module does while it runs

The compiler checks indices, division, roots and whole numbers. A zero divisor or negative square root ends the current call with an `arithmetic` gap. Only the compiler knows which operations its fault codes describe, so it makes this decision inside the module. A host still treats a negative return, bad index, overflow or trap as a stopped rule. Both `arithmetic` and an explicit `cannot_measure` discard the current call's pending measurements.

`judge` begins each time with empty memory and a full budget. Memory is only handed out and never given back during one call. That is simple, and no rule of a sound size comes near the end of it. What came before cannot leave anything behind.

A profile and a reading each occupy one integer, like a place. [`along.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/check/measures/along.rs) checks that a side is a line or a sequence of lines and that each distance is a length. It supplies the remaining budget before work that can grow, then debits `along_steps()` and checks the result for a reason. Only a rule that walks the readings needs a list of them.

The choice of `nearest_gap` or `paired_gap` sets a selector at compile time. The compiler can check for a length such as `mm(850)`. Only the engine can tell whether the walk is long enough for `first`. Use `up_to` to accept a shorter walk.

A module imports only the words of the engine that its rule uses.

## Lines for a profiler

With `--lines` the module also says for each instruction which line it comes from, in DWARF. The code itself is the same, byte for byte. The test `lines_lie_beside_the_code_and_do_not_change_it` holds that. So what [[Profiling]] says about such a module is true for the one that a host gets.

## If you change it

- **Python is right.** `make test-wasm` and `make test-native` judge the same maps with the module and with plain Python, and compare the whole reports.
- **To accept more of Python**, first ask whether it does the same in each version that `pyproject.toml` allows. If not, refuse it, and say what to write.
- **A new reason to stop** needs a number in `Fault`, and its text in [`lox-try.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/bin/lox-try.rs). A host shows only the number.
- **A new word of the engine** goes into [`words.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/words.rs) only if the library in Python has it too.
