# Schema

The crate `schema/`. It reads a `schema.toml` and prints what the engine and each language need. How to write one is in the [README](https://github.com/eddieland/loxodrome-rs/blob/main/README.md#what-there-is-on-a-map).

```text
schema.toml -> layout -> JSON for the engine
                      -> kinds.py, kinds.rs, kinds.ts
```

## The layout

[`tables.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/tables.rs) reads the TOML, and [`layout.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/layout.rs) makes the layout from it: every kind with its number, every property with those that it has from the kinds above it, and every quantity with its units. All printers read the layout, and none reads the TOML. A new language is one more printer.

Kinds and properties are lists and not tables, because their order gives them their numbers. A module has those numbers in it. So to change the order of two properties is a change of the schema, even if it means the same to a reader.

A kind that others are a sort of has no table and no number. In [`tests/park`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml) a net and a slide are each a frame. A rule on frames is then a rule on both.

**The check of the schema is stricter than any one language.** A name must work in all three, so it refuses a word that is taken in one of them, and two names that would be the same in camel case. It also asks for `about` everywhere: that text becomes the comment above the type, which is all that most people who write a rule will read. Each quantity has exactly one unit that counts 1, the smallest. Values are kept in that one.

**Vertex heights** have a unit in the row key, either `heights_um` or `heights_mm`, with whole counts. These names are reserved. Examples and tables must give heights that convert exactly to whole micrometers. The following rounding rule applies to quantity properties.

**A decimal half step can move when the unit changes.** The engine reads a row number as a binary floating-point value, multiplies by the unit factor and rounds to the nearest whole base unit. An exact half goes away from zero. For example, `500.5 um` gives 501 µm. Both `0.5005 mm` and `0.0005005 m` give a product just below 500.5 and round to 500 µm. The same happens with the opposite sign. If the decimal tie must be exact, round once in decimal before writing the row and supply `501` in `um`.

## The digest

A rule is built for one schema. If the schema changes, a module can ask for property 3 and get another one. The digest stops that. It is a short name for the schema, a module has it, and the engine refuses a module with another one.

**It leaves out what a rule cannot see**: texts, the version, and the names of classes. So a better `about` makes no module old. A new property does, also if a rule does not read it, because it can move the numbers of the others. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-digest-is) says exactly what goes in, and [`digest/`](https://github.com/eddieland/loxodrome-rs/blob/main/digest/src/lib.rs) is the one place that works it out. The engine does that itself for each schema that it opens. It does not believe the one that stands there.

The digest finds mistakes and not attacks. Anybody can make a module with the right digest and other code.

Files with the name `words` and modules in the folder `measures` have digests of their own, of their bytes. So a change in `words.py` makes the rules in Python old, and those in Rust not.

## What is printed

| File | Printed by | When |
| --- | --- | --- |
| `kinds.py` | [`python.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/python.rs) | When `loxodrome.rules` loads the schema, if it differs |
| `kinds.rs` | [`rust.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/rust.rs) | By `build.rs` of the crate with the rules, in each build |
| `kinds.ts` | [`typescript.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/typescript.rs) | By `make types` |

None of them is in git. A printed file that is committed is soon an old one, and nobody sees that by looking at it.

In each language a kind is a class of its own, and a quantity is a type of its own. So a weight does not go where a length belongs, and a post does not go where a swing belongs. That is found before the rule runs, by mypy, by the compiler of Rust, or by the check of TypeScript.

**A value that nobody knows is no value in the types.** To read it ends the rule, with an exception in Python and TypeScript and with `?` in Rust. A value that can be none is in the type, as `None`, `null` or an `Option`. So the author has to say what none means, and does not have to think of what is not known.

## What the engine measures

[`engine.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/engine.toml) declares some measurements of the engine, such as `crossings`, in the same form in which a schema declares its own. They are printed with each schema. They are no part of its digest. If a schema declares one with the same name, its own is printed instead. How a schema gets measurements of its own is on the page [[Modules]].

## What would break it

- **A printer that reads something that the layout does not have.** Then two languages can have two meanings for one schema.
- **Something new in the layout that a rule can see, and that the digest leaves out.** Old modules would go on with old numbers. The test `what_a_rule_cannot_see_does_not_count` has the list of what may be left out.
- **A default that is new.** What is false or empty does not count in the digest. So a new name in the layout may only be written where it says something other than before.
