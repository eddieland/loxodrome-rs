# Python compiler

A Python rule can pass its examples in Python and still fail to build. The program `lox-compile` in `compiler/` accepts the part of Python that it can translate to WebAssembly. Start with the line in its error message. For a rule that built but gave a surprising result, see [[Debug a rule]].

## Why there is one

The same source file must work as plain Python for inspection and as a small [[module|Modules]] in a browser. Bundling a full Python runtime with a rule would make the second route expensive. The compiler reads the file directly. TypeScript has a separate reader and uses the same code generator. See [[Rust and TypeScript]].

The compiler aims to match Python for the constructs it accepts. It rejects `sum` over floats because Python's `sum` corrects for rounding and plain additions do not, so the last digits can differ. Use a loop to write the order explicitly. Compiled integers are signed 64-bit values, and overflow stops the rule.

## The way of a file

| Step | Where | What it does |
| --- | --- | --- |
| Read | [`lex.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/lex.rs), [`parse.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/parse.rs) | A tree of the file, with a line and a column at each part |
| Names | [`world.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/world.rs) | What each name means, over the rule, its words and the kinds of the schema |
| The rule | [`declare.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/declare.rs) | What `@rule(…)` says |
| Types and code | [`check.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/check.rs) | A type for each expression, and its instructions |
| Bytes | [`module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/module.rs) | The module, with its imports and its section |

Before resolving names, [`plain.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/plain.rs) lowers a plain check to a measurement.
For `each=pairs(Post, within=m(2))` the engine still judges one post. The compiler
moves the two-argument body into a helper and calls it for each neighbour
with a larger id. A return ends that call. A skip leaves the next neighbour
available. The loop calls `precedes` even when the selected end comes second,
so the engine can report an unselected owner. Two different kinds need no
ordering test. The interpreter uses the same search and emission calls.
The `near_pair` search keeps the shorter of the two local projections
for a same-kind pair. Both the cutoff and the reading use that distance.
The plain checker records the names of limits compared directly with
`distance(a, b)` or `distance(b, a)`. Settings and profiles check only
those names against the radius. Calculations and helpers are left alone.

Types and code come in one pass. When the type of an expression is known, there is nothing left to find out about it. The pass begins at the rule and goes only where the rule leads. An unused helper can have a type error or an unsupported body. Code that runs when Python loads the file still has to be readable. A `try` at the top is refused.

The compiler reads `kinds.py` like any other file. Each schema quantity has
its own identity, even if it shares a name with a built-in type.
[Unit names](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/units.rs)
resolve through the import scope. A unit on a recorded number keeps its fraction. A written number has to come to a whole base count, so `pct(5.04)` does not build. A measurement or a product of two lengths keeps
its fractional part. Slope scales the numerator before the checked divide.
See the [operation order and park comparisons](https://github.com/eddieland/loxodrome-rs/blob/main/docs/units-park.md).

**The compiler never runs Python.** A separate step, `lox said`, loads the file as Python and records what the rule says about itself. The compiler reads id, version, kind, link, limit and reach again from the source. If the six fields disagree, it refuses the rule. That check cannot detect old examples. Use the `make try` command in [[A tour]] to run both steps in order.

## Tables and dicts

A [fixed dictionary](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/check/tables.rs)
uses list storage for pairs in source order. Each function initialises a
file-level table once per call, outside its loops. A name that first gets a
fixed table can get another one later, or a dict of the function. Its type stays
fixed, so the checker refuses writes through it, whatever it holds by then. A
name that first gets a `dict` never gets a fixed table. The checker also looks
for shared mutable state in file-level values. Ordinary literals need no annotation.
After all the files load, Python compares each table the rule reads with
its source literal, including the order and types of the entries. Example
helpers can read the table. Changing it while loading another rule stops
the rules that depend on it.

A lookup compares typed slots in a loop charged to the rule. Text and
schema choices share interned text numbers. Thing handles also occupy
32 bits and are equal by number in Python too, so things can be keys. Compare whole numbers as signed 64-bit values.
Extend bools for comparison with whole numbers, including inside tuples.
Check duplicate keys with the same equality before emitting code.
A separate presence flag distinguishes a stored `None` from a miss.
A missing subscript gives stop code 16. The two arguments of `get` run
in order before the search.

Limits stand in the signature or settings file. Reading a table to choose
a limit would leave the settings reader without a number before judgement.

A dict that a function makes has the same rows and can grow. The type tells
the two apart. A table of the file and a `Mapping` are fixed, a `dict` is not.
A dict fits where a `Mapping` is wanted, and never the other way round. Inside
a list or another dict the types have to be equal, because a write through the
list could otherwise put a fixed table where somebody fills a dict. Two names
hold one address, so an alias needs no care.

- **Growth.** A row has 8 bytes for each part of key and value. Full
  storage moves to twice the room. Its old bytes stay taken until the next
  thing is judged. No memory left is stop 4.
- **Cost.** A read or a write scans the rows and pays for each. There is no
  index: a rule counts some dozens of things, and for those a scan is faster.
  A count over `n` different keys takes `n²` steps or so. About 10,000
  use up the usual budget in 0.1 s, and that is stop 3.
- **No `del`.** Of five rules that wanted a dict, none got shorter with
  `del` or `pop`. Without them a row keeps its index, the order is that of
  the first write, and the count alone tells whether a dict has changed.
- **Loops.** Python raises `RuntimeError` if a dict has another size when a loop
  asks for its next key, also after the last one. The loop compares the
  count at the same moment and gives stop 17. It can only be seen while the
  rule runs, since a helper can hold the dict under another name. Loops ask
  for it only if `judge` or a helper that it reaches can give some dict a key.
  Other rules keep the bytes that they had with fixed tables alone, with one
  exception: a table at the top of a file is never `None`, even if its
  annotation says `| None`. A check for that became a few bytes shorter.
- **Order of a write.** In `d[k] = v` Python works out `v`, `d`, `k`. In
  `d[k] += v` it is `d`, `k`, the old value, `v`. A value can fill the same
  dict, so the row is looked for after all of them.

[Random rules](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_filled_dicts.py)
compare all this with Python.

## What it refuses

For a table of what compiles, what does not and what to write instead, see [which Python compiles](https://github.com/eddieland/loxodrome-rs/blob/main/docs/python/subset.md). A [test](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_python_subset.py) builds each of its snippets, so change that page with the compiler. The reasons behind the refusals are here.

Most refusals suggest a way to rewrite the code. Try the first case with `an_underscore_cannot_be_assigned_twice_in_one_target` in [lib.rs](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/lib.rs).

- **A name used twice in one unpacking**. Python keeps the last value, but the compiler takes a tuple off the stack in reverse order. Write `first, last = pair`. Even `_` is an ordinary name, also inside a loop, a comprehension or a `lambda`.
- **Shared state.** A `global` assignment could make the answer depend on call order.
- **Catching an unknown.** A `try` could hide a missing value and turn a gap into a pass.
- **Implicit conditions.** A quantity is neither true nor false, as in Python. Compare it. A list, a number or a text works as a condition.
- **Unordered values.** Avoid sets and ordering comparisons between things.
- **Unsupported constructs.** These include `del`, `**` unpacking, powers, user-defined decorators, nested functions, files and wildcard imports.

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
- **A new reason to stop** needs a number in `Fault`, and its text in [`digest/src/module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/digest/src/module.rs).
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
