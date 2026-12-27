# Three hosts

Could a browser and a command disagree about a swing with 1000 mm per seat? Before looking at floating point, check whether both saw the same age group, profile and map revision.

## How three good implementations could disagree

Suppose each host compared the number itself. The [playground rule](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/rules/swing_room.toml) requires 1200 mm, or 900 for toddlers. One host might fall back to 1200 when the age group is absent. Another might use the most generous limit. Both miss the third answer, [[no verdict|Missing values]].

There is one implementation of that comparison in [judge.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs). The rule supplies a measurement. The engine resolves exceptions, rounds, compares and creates the finding. A host decides when to run and collects the results.

```mermaid
flowchart TD
  M[Compiled rule] --> N[Native]
  M --> B[Page]
  P[Python function] --> H[Plain Python host]
  N --> E[Same Rust engine source]
  B --> E
  H --> E
```

**Language and host are different choices.** A TypeScript rule can run in the native host. A Rust rule can run on a page. Python can take either route as a compiled rule, or run as a function for inspection. [[Judging in pieces]] uses modules in every host.

## What to compare

1. Start with [the same map](https://github.com/eddieland/loxodrome-rs/blob/main/example/data/playground.json) and `swing.room`. [`test_the_small_map`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py) expects `by-the-gate` at 812 mm against 1200, and `new-one` without a seat count. Compare **both** the finding and the gap.
2. Try the [busy profile](https://github.com/eddieland/loxodrome-rs/blob/main/example/data/busy.toml). The module's examples still use the original settings. The live findings move to `tried`. Comparing only the main list could make an active rule look idle.
3. After an edit, compare with a fresh run. A new net can come close to a post that never read it. Python's `Live` asks the engine about new neighbours too. See `test_what_comes_near_after_an_edit_is_seen` in the same test file.

[tests/wasm.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/wasm.mjs) runs the page code in Node. [tests/native.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/native.mjs) checks the native command. Both compare reports with Python. Run `make test-native` from the repository root. It includes those checks. [tests/page.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/page.mjs) also drags a swing in Chromium.

[The broken park cases](https://github.com/eddieland/loxodrome-rs/blob/main/tests/bad-rows.mjs) pass the original JSON text to all three hosts, including Python's `example.judge`. This lets the same reader report a parse failure. Compare `problems` and the main and trial verdicts. [[Hosts]] lists the command statuses.

## Where agreement ends

A shared engine costs three builds and adapters for the same calls. It cannot make source languages round alike. Python rounds 2.5 to 2, JavaScript to 3. Check the [language differences](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md#where-the-languages-differ) when translating a rule.

Nor can the engine make a browser interrupt a running Rust module. [[Hosts]] describes budgets and how the page marks stale results. Compare completed work under the same settings. Matching the native aggregate step limit across workers is still open.
