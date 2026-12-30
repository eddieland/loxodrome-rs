# Modules

A `.wasm` file carries one compiled rule or a set of shared measurements. A rule file contains its examples and settings. A host can read that description before running the code. For why WebAssembly and what a rule may ask, see [[Running a compiled rule]]. For a rejected build, start with [[Module checks]].

## Small on purpose

A rule module has `judge`, which takes two numbers and gives one. It asks the engine with words, which take and give numbers. The calls use handles for structured data. The host reads the result fields from memory as the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-module-has) specifies. Adding a language needs no new adapter in the host. [`rules.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/rules.mjs) is one file without dependencies.

A custom section holds the rule description as JSON. The settings file is optional at run time. A caller still needs the matching layout and any measurement modules the rule calls.

Properties and kinds have numbers. The [shared compiler](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/module.rs) imports globals for the ones a Python or TypeScript rule uses. The host supplies a property number or a kind bitmask from the layout. For example, both `post_clear` modules import `property.0` for `post.carries`, and `kind.0` and `kind.1` for `post` and `frame`. The Rust build embeds the layout's numbers and lists the schema's properties in layout order. A text's number can change from map to map, so the host supplies those numbers afresh.

[`lox find`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/find.md) and `lox schema-change` share the [compiled analysis](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/expectations.rs). It follows calls from `judge` and the measurement exports used by that rule. It combines the resulting candidates with the engine's own use of links, exception selectors and pins. The shared compiler can retain additional subject types in `lox.reports`. A search target alone need never appear in a finding.

## From code to a module

The Rust compiler produces a module without the rule description. `lox-schema finish` ([`module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/module.rs)) adds it. The [[Python Compiler]] writes the section itself for Python and TypeScript. For Rust, `finish` does the following.

1. It combines the rule's declaration with the limit, severity and exceptions from the Python decorator or adjacent settings file.
2. It checks the schema and helper digests against the current files.
3. It writes the `rule` section and removes function names and debug information.

**The stamp** ties the two Rust builds together. A native program prints the declaration and examples. A WebAssembly module judges. Rebuilding just one could pair new examples with old code. Both builds carry a number derived from the schema, words and rule source. `finish` compares the stamps and removes them.

## What is refused

The engine checks the schema, the helper files the module names, the core word version and the editions of the measurements it calls. A mismatch requires a rebuild. See `a_rule_that_does_not_fit_is_refused` in [judge_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs).

## Budgets

A budget can stop a runaway loop or many finite searches. It cannot guarantee
fair access to a shared machine. Each call to
`reachable` starts afresh. Check [the cost per start](https://github.com/eddieland/loxodrome-rs/blob/main/docs/links.md#cost-per-start)
when judging every member of a large component.

| | Steps | Memory |
| --- | --- | --- |
| A module from Python or TypeScript, by itself | 200,000,000 in one judgement | 16 MiB |
| A module from Rust, by itself | no limit | no limit |
| The native host, for each rule | Up to `STEPS` per call at the default multiplier, subject to the remaining aggregate fuel | 32 MiB per module |

The default aggregate allowance is **`STEPS` plus `STEPS_EACH` per first thing**. Link occurrences share that allowance. Each call gets the smaller of the per-call cap and the remaining allowance. Checked pieces calculate their own totals from the jobs queued for the rule on each piece. The [native host defines both constants](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/lib.rs) and [`Running` applies the limits](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/running.rs). `collect_the_native_budget_counterexample` in [piece_search.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/piece_search.rs) shows the difference between a whole run and checked pieces.

The compiler's own limits work even in a page and can identify a line. The compiler defines its step limit in [`lib.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/lib.rs) and its memory limit in [`module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/module.rs).

A rule that has a reason gets more by [`budgets.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/budgets.toml) beside the schema. Give a multiplier up to 100 and explain why. Reviewers can see the reason beside the number. It scales steps, memory and time together.

The limits inside a module are fixed when it is built. So a rule has to be built again after a change of its budget.

## Measurements that rules share

A schema can declare a measurement that the engine does not have, and a module makes it. Rules in each language call the same one. In [`tests/park`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/measures/lib.rs) there are nine, such as how deep the sand is at the foot of a chute. How to write one is in the [geometry guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#measurements-for-all-three).

**The host links the function directly into the rule.** No list of names is looked up during a judgement. Only a host that counts puts a function of its own between the two.

**A rule is tied to the edition of what it calls.** The edition is the digest of the bytes of the module. The examples of a rule hold for the measurement with which they were tried. After a change, rebuild callers and check the examples again. Both `make try` and `lox-judge` check examples before judging a map. The edition depends on the bytes even when measured values stay the same.

**A measurement gets only what is known.** So no author of one has to ask whether a value is there. If it does not know the answer itself, it leaves a reason in the engine. The rule hands on the number of the reason without reading it, and the report says what was missing on which thing.

**An invalid result stops the rule.** NaN is "not known" and infinity is "none", so any other odd number is a fault of the measurement. The library checks the answer against the declared type. Where a rule could catch the error, in plain Python, it also keeps the first fault, so a rule that catches everything still stops. The tests in [`measures.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/measures.rs) try this with modules that lie.

A measurement cannot call another declared measurement. This avoids cycles and any dependency on load order.

The module starts anew with the rule on each map, and it spends from the budget of the rule. In plain Python there is no module for the rule, so `loxodrome.rules` runs the measurement with the native host in its library. There each question has a budget of its own.
