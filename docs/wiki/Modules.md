# Modules

A module is one compiled rule, or some measurements that rules share. It is WebAssembly, so the same bytes run in a page and outside of one. What it exports, imports and leaves in its memory stands in the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-module-has). This page says why it is so, and what happens on the way.

## Small on purpose

A module has `judge`, which takes two numbers and gives one. It asks the engine with words, which take and give numbers. No text and no structure goes from one side to the other. So a new language needs no library of glue on the side of the host, and a host is short: [`rules.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/rules.mjs) is one file without dependencies.

Everything that a host needs to know lies in the module, as JSON in a section of its own. Nobody has to keep a second file beside it.

The numbers of properties and kinds can be imported, or stand in the code. The [[Python Compiler]] imports what it uses. Rust and TypeScript have them in the code, because a compiler for those languages has no way to ask for a number of the host that has a name. The digest of the schema makes both sound. The numbers of texts are different on each map, so these are always asked for.

## From code to a module

A compiler writes a module that knows nothing of its section. `lox-schema finish` ([`module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/module.rs)) makes a whole one of it. The [[Python Compiler]] writes the section itself.

1. It reads what the rule says about itself, and puts the file beside the rule into it: the limit, the severity, the exceptions.
2. It compares the digests of the schema and of the words with those of now.
3. It writes the section `rule`, and takes away the names of functions and what only a debugger reads.

**The stamp** ties the two halves of a rule in Rust together. Such a rule is built twice: as a program that says what the rule is, and as the module. If only one of them is built again, the module would carry the examples of another edition. So both have a number that is worked out from the schema, the words and the source of the rule. `finish` compares the two and takes the stamp away.

## What is refused

The engine compares what a module was built for with what there is: the schema, each file with words, the meaning of the words of the engine, and the edition of each measurement. If one differs, the module is refused, and has to be built again. No list says which editions go together. Such a list would be wrong one day, and a build takes seconds.

## Budgets

A budget is for mistakes: a loop that does not end, or a loop in a loop. It is not there to share a computer fairly.

| | Steps | Memory |
| --- | --- | --- |
| A module from Python or TypeScript, by itself | 200,000,000 in one judgement | 16 MB |
| A module from Rust, by itself | no limit | no limit |
| The native host, for each module | 5·10⁹ in one judgement, and 10⁸ for each thing on average | 32 MB |

The first one stops by itself because a page has no way to stop a module that runs. It also knows the line. The numbers stand in [`lib.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/lib.rs) of the compiler and in [`lib.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/lib.rs) of the host. The memory of such a module stands in [`module.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/compiler/src/module.rs) of the compiler, and that of the host in [`running.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/running.rs).

A rule that has a reason gets more by [`budgets.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/budgets.toml) beside the schema: how many times as much, up to 100, and why. That is one number for steps, memory and time together. Nobody could say how much of each a rule needs. It stands beside the schema and not in the code of the rule, so whoever reviews it sees the number and the reason together.

The limits inside a module are fixed when it is built. So a rule has to be built again after a change of its budget.

## Measurements that rules share

A schema can declare a measurement that the engine does not have, and a module makes it. Rules in each language call the same one. In [`tests/park`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/measures/lib.rs) there are nine, such as how deep the sand is at the foot of a chute. How to write one is in the [README](https://github.com/eddieland/loxodrome-rs/blob/main/README.md#measurements-for-all-three).

**The host links the function directly into the rule.** No list of names is looked up during a judgement. Only a host that counts puts a function of its own between the two.

**A rule is tied to the edition of what it calls.** The edition is the digest of the bytes of the module. The examples of a rule hold for the measurement with which they were tried. If it changes, they have to be tried again: `make try` does that, and `lox-judge` before it judges a map. The price is that each change of a measurement makes its rules old, also one that changes no value.

**A measurement gets only what is known.** So no author of one has to ask whether a value is there. If it does not know the answer itself, it leaves a reason in the engine. The rule hands on the number of the reason without reading it, and the report says what was missing on which thing.

**What means nothing stops the rule.** NaN is "not known" and infinity is "none", so any other odd number is a fault of the measurement. The library of each language looks at every answer. Where a rule could catch the error, in plain Python, it also keeps the first fault, so a rule that catches everything still stops. The tests in [`measures.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/measures.rs) try this with modules that lie.

A measurement calls no other one that a schema declares. Then no order is needed in which they are opened, and no circle can be.

The module starts anew with the rule on each map, and it spends from the budget of the rule. In plain Python there is no module for the rule, so `loxodrome.rules` runs the measurement with the native host in its library. There each question has a budget of its own.
