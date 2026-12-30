# Running a compiled rule

Why WebAssembly? A browser and a native command can run **the same bytes**, including the rule's examples. Neither needs the author's compiler or interpreter. The host has one interface to implement, however many languages produce rules.

## Give it less than a map

It would be convenient to hand each rule all the rows and let it remember a previous answer. Now run the rule after an edit. A saved row number can name a different thing. In a cut map even the row count can change. A rule that reads a clock would make replay harder still.

Instead a module exports memory and `judge`. The host passes numbers for the thing under judgement and the other end of a link, if any. There are three kinds of request.

- Public engine operations, called **words**, such as `line_length`. The list lives in [each_word](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/session.rs).
- The numbers for declared properties, kinds and texts, and functions from the measurement modules it names.
- The size and members of lists it acquires. There is no word for a stable row number or the size of the entire map. The interface supplies no filesystem, clock or network.

```mermaid
flowchart LR
  H[Host] -->|judge| R[Rule]
  R -->|Words| E[Engine]
  R -->|Named call| M[Measurement]
  M -->|Words| E
```

A measurement cannot import another measurement. A rule asks about nearby things within its declared `reach`. Asking for more than declared is an error. A search from a linked shape that cannot fit in the remaining reach can instead give a `beyond_reach` gap.

## What comes back

A result code distinguishes one returned measurement, an empty return and no verdict. For an empty return, the host calls `judge_emitted` to finish any values staged with `emit`. Only a zero result from `judge_emitted` calls for `judge_nothing`. This lets the engine distinguish a completed search with no targets from one whose readings all passed. For a returned measurement or a gap, the host reads the accompanying numbers from memory. The engine decides what to report. A negative result, trap or unreadable answer stops the rule. Earlier findings from that rule are discarded. See the [memory layout](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-module-has).

A scoped callback opens `emit_begin` with a target and optional place on the judged thing. Close it with `emit` or `emit_gap`. An unanswered read in that interval leaves a gap with this target's key. A return of no verdict for the whole call still discards all staged answers. `rule_bound` supplies the direction, reason and subject of a bounded reading. The engine retains that information when replaying a measurement for another profile.

The host starts a new instance for each map, including after an edit, and for each example map. **Calls on the same map can share one instance and its linear memory.** Keep no state between judgements. Places, lists and reasons are temporary. Examples run in both orders to expose state leaks, but no example proves independence on every path.

## The price of running a loop

The compiler for Python and TypeScript accepts a subset and inserts its own checks. Rust relies on the host for fuel. The native host meters instructions, charges for calls to the engine and limits memory. [[Modules]] gives the numbers. A limit can catch a mistake such as an endless loop while following links.

Fuel does not bound compilation time or the duration of every engine call. The ordinary page cannot pre-empt a running module. Keep unfamiliar modules in a process you can stop. The module interface also says nothing about the safety of executing source files at build time. How to check independence of arbitrary code remains open.

Follow `a_rule_may_ask_only_what_the_contract_names`, `each_example_gets_a_start_and_is_judged_twice` and `what_does_not_end_is_stopped` in [modules.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/modules.rs). For a rule that used its row number as data, see [[Judging in pieces]].

For [[profiles along lines|Along a line]], the engine can keep geometry
work across calls. This changes neither the life of a handle nor the
step count. Never store a reading or a handle in the module for later
judgements.
