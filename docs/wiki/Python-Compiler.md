# Python compiler

Use `lox check FOLDER` before judging a map. For each Python pass, it checks types with strict mypy and runs Ruff. After an edit it checks types again, reloads the file and reruns its examples. Ruff can remove an import used only in a type comment or through a lookup in the module’s globals. The checked source builds the same module as `lox judge`. Examples must pass in both Python and WebAssembly. The host shares the judge's checks through settings, budgets and compiled examples. Run `lox judge` with the map and profile to check the actual rows. The program `lox-compile` in `compiler/` accepts the part of Python that it can translate to WebAssembly. Start with the line in its error message. For a rule that built but gave a surprising result, see [[Debug a rule]].

[Folder checks](https://github.com/eddieland/loxodrome-rs/blob/main/docs/many-rules.md#which-command-proves-a-rule-runs) cover Python. They report conflicting ids in mixed folders and count skipped Rust and TypeScript files on stderr. For each Rust or TypeScript file selected in a mixed folder, `check` reads the syntax without executing the file. It requires one declaration with a literal id, ignoring declarations in comments and strings. Otherwise it names the file and exits 2 because it cannot rule out a duplicate. Use `make judge` to run all three languages.

## Why there is one

The same source file must work as plain Python for inspection and as a small [[module|Modules]] in a browser. Bundling a full Python runtime with a rule would make the second route expensive. The compiler reads the file directly. TypeScript has a separate reader and uses the same code generator. See [[Rust and TypeScript]].

The compiler aims to match Python for the constructs it accepts. It rejects `sum` over floats because Python versions can add the numbers in different ways and disagree in the last digits. Use a loop to write the order explicitly. Compiled integers are signed 64-bit values, and overflow stops the rule.

## Python expressions in a port

- `x**2` with an integer base evaluates `x` once and uses one checked multiplication. Unary minus still applies after the power. A float power can differ by a bit from multiplication. For example, on Linux with Python 3.12, `2.759**2` gives `7.612080999999999` and `2.759 * 2.759` gives `7.612081`. Write the product explicitly if that is the reading you want.
- `items.count(x)` evaluates the argument once and makes one budgeted pass with the compiler's equality test. The integer count needs no second list. A NaN can match by identity in Python, so the compiler guards against that as for membership.
- `items += more` extends a named list from a compatible list. It pays for each append, with the same storage growth. Aliases see the changes. Taking the starting length once also handles `items += items`.
- `pop` would shrink a shared list. Even removing the last item in constant time would require revisiting reverse iterators, which keep their starting length. For an indexed removal the tail would also need to move. Use a read at `[-1]` or loop over `reversed(items)` when no removal is needed.
- A recursive call needs a stack bound and accounting across calls. Python and WebAssembly can run out of stack at different depths. Use a loop and an explicit list of work instead.

A fixed order alone cannot make float `sum` portable. For `[1e16, 1.0, -1e16]` ordinary addition gives zero and Python 3.12's compensated sum gives one. A loop makes the rounding after each addition explicit.

## The way of a file

| Step | Where | What it does |
| --- | --- | --- |
| Read | [`lex.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/lex.rs), [`parse.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/parse.rs) | A tree of the file, with a line and a column at each part |
| Names | [`world.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/world.rs) | What each name means, over the rule, its words and the kinds of the schema |
| The rule | [`declare.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/declare.rs) | What `@rule(…)` says |
| Types and code | [`check.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/check.rs) | A type for each expression, and its instructions |
| Bytes | [`module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/module.rs) | The module, with its imports and its section |

Types and code come in one pass. When the type of an expression is known, there is nothing left to find out about it. The pass begins at the rule and goes only where the rule leads. The compiler skips unused helpers. Strict mypy still checks their types, so an unsupported body can pass there only if it is well typed. Code that runs when Python loads the file still has to be readable. A `try` at the top is refused.

The compiler has no kind of the playground in it, and no quantity but the length. It reads `kinds.py` like any other file. A schema of your own needs no change here.

**The compiler never runs Python.** A separate step, `lox said`, loads the file as Python and records what the rule says about itself. The compiler reads id, version, kind, link, limit and reach again from the source. If the six fields disagree, it refuses the rule. That check cannot detect old examples. Use the `make try` command in [[A tour]] to run both steps in order.

## What it refuses

Each refusal suggests a way to rewrite the code. Try the first case with `an_underscore_cannot_be_assigned_twice_in_one_target` in [lib.rs](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/lib.rs).

- **A name used twice in one unpacking**. Python keeps the last value, but the compiler takes a tuple off the stack in reverse order. Write `first, last = pair`. Even `_` is an ordinary name, also inside a loop, a comprehension or a `lambda`.
- **Shared state.** A `global` assignment could make the answer depend on call order.
- **Catching an unknown.** A `try` could hide a missing value and turn a gap into a pass.
- **Implicit conditions.** Say what zero means. Use an explicit test on a quantity or a list.
- **Unordered values.** Avoid sets and ordering comparisons between things.
- **Unsupported constructs.** These include dictionaries, powers other than integer squares, user-defined decorators, nested functions, files and wildcard imports.

A mistake of the author gets the same care. If a name is not there, the message names the nearest one that is. A quantity that is added to a plain number gets the unit to write.

## What a module does while it runs

The compiler checks indices, division, roots and signed 64-bit arithmetic. A zero divisor or negative square root gives the current judgement an `arithmetic` gap. The module translates these faults before returning to the host. Use `square_root(value, thing)` and `logarithm(value, thing)` for the same checked domain behaviour in both compiled and interpreted Python. A bare `ValueError` stops an interpreted rule. A bad index, overflow or trap stops the rule. Outside an emission, an `arithmetic` or `cannot_measure` gap discards the pending measurements from that call. In `emit(other, lambda: Measured(read(other)))` the compiler opens the emission before evaluating the expression. Missing reads and checked arithmetic leave that expression with a keyed gap and execution continues. The expression must produce one measurement on success. Returning `Measured.nothing()` inside it stops the rule.

Each call to `judge` resets the allocation pointer, fault and step counter in [module.rs](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/module.rs). The host can reuse the instance across judgements of one map. Earlier allocations can be reused, and bytes a later call leaves untouched retain their contents. See [[Running a compiled rule]].

A profile and a reading in [[Along a line]] each occupy one integer, like a place. [`along.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/check/measures/along.rs) checks that a side is a line or a sequence of lines and that each distance is a length. It supplies the remaining budget before work that can grow, then debits `along_steps()` and checks the result for a reason. Only a rule that walks the readings needs a list of them.

The choice of `nearest_gap` or `paired_gap` sets a selector at compile time. The compiler can check for a length such as `mm(850)`. Only the engine can tell whether the walk is long enough for `first`. Use `up_to` to accept a shorter walk.

A module imports only the words of the engine that its rule uses.
For `part in text` the compiler evaluates the part and then the text
once each. It selects list membership or a [text test](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#text-tests)
by type. Text tests pay for the bounded scan before calling the engine.

## Lines for a profiler

With `--lines` the module also says for each instruction which line it comes from, in DWARF. The code itself is the same, byte for byte. The test `lines_lie_beside_the_code_and_do_not_change_it` holds that. So what [[Profiling]] says about such a module is true for the one that a host gets.

## If you change it

- **Python is right.** `make test-wasm` and `make test-native` judge the same maps with the module and with plain Python, and compare the whole reports.
- **Try new combinations** with `make test-random-rules seed=48 count=500`. The [generator](https://github.com/eddieland/loxodrome-rs/tree/main/tests/random_rules) checks the same rule against Python, Node and Rust, on a whole park and on joined pieces.
- **To accept more of Python**, first ask whether it does the same in each version that `pyproject.toml` allows. If not, refuse it, and say what to write.
- **A new reason to stop** needs a number in `Fault`, and its text in [`lox-try.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/bin/lox-try.rs). A host shows only the number.
- **A new word of the engine** goes into [`words.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/words.rs) only if the library in Python has it too.

## Ordering things

`in_order` in Python and `inOrder` in TypeScript copy resolved things,
optionally with one reading per occurrence. Check each floating key before
sorting, even on a singleton. NaN and either infinity give an `arithmetic`
gap on the thing being keyed. A bottom-up merge takes
O(n log n) comparisons and O(n) space. Charge each pass before starting it.
Byte 60 holds the first subject so even a helper can put it second when
calling `precedes`. This keeps a sort out of symmetric pair selection.
The optional `in_order` entry in `lox.calls` lets offline search recognise
the operation without inferring it from pair guards.

## Reachable things

The neighbour expression uses the normal checker and emits ordinary link
reads. The compiler reuses two frontier lists and marks a handle in a sparse
bitmap on discovery, before appending it. Clear every allocated page because
the next judgement can reuse the same memory. Sort each new layer by id,
append it to the answer and swap frontiers. The optional `reachable` entry
in `lox.calls` identifies this operation for search. Neither entry grants
access. For large components see [measurements](https://github.com/eddieland/loxodrome-rs/blob/main/docs/links.md).
