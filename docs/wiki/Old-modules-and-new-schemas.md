# Old modules and new schemas

Can we keep yesterday's module after changing `schema.toml`? Try two edits to the playground. Improve the description of `seats`. Then change a choice in `age_group`. Only the second changes what a rule can observe.

For a proposal to check only what a rule needs, see [What does a compiled rule expect of a schema?](https://github.com/eddieland/loxodrome-rs/blob/main/docs/expectations.md). The experiment leaves the current loader unchanged.

## Why a version number is too little

A developer could forget to raise it. And two identical layouts can carry different versions. A compiled rule may already have a property number in its code. If that slot now means something else, a plausible measurement is worse than an error.

So first resolve the schema into its [[layout|Schema]]. A **digest** is a short name computed from the data. The engine recomputes it when it opens the layout. It then checks the rule against that layout.

## What changed?

| Edit | Consequence |
| --- | --- |
| Only a kind or property `about`, or schema version | The schema digest stays the same. Regenerate the printed types to see changed comments. |
| A property, order that changes slot numbers, choices or a unit factor | The digest changes. Rebuild affected schema-bound modules, even rules that never ask about that property. |
| A byte in `words.py` | The layout records a new file digest. Rules naming the previous file digest no longer fit. A Rust rule naming only `words.rs` is unaffected. |
| A measurement module | Each exported measurement gets the edition of the module bytes. Rebuild callers against the new edition. An unrelated measurement declaration alone leaves the schema digest alone. |
| A limit for a run | Use a permitted profile override. Its `version` refers to the rule. A mismatch can produce a note. Examples keep the settings from the build. |

The project supports one current contract. Regenerate maps and rebuild modules after a breaking change. Update consumers to use the current report fields.

There are two more checks. `format` identifies how to read the data. Unknown fields in a rule declaration are refused, so an added field can be rejected safely by an older reader. Changing the meaning of an existing field needs a format change. `words_of_core` identifies the meaning of the engine operations. A new import still needs a host that offers it.

Only layout 2, rule format 2 and core revision 2 are supported. Rebuild after changing a geometry type, required flag, survey unit, vertical datum or validation severity.

## Recover a refused build

Read the refusal in [rule.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rule.rs). Start with the schema and helper files the program actually opened. Rebuild the measurements first, regenerate the layout with those editions present, then rebuild the calling rules and check their examples. In the park, `make measures` builds the measurements. The [[tour|A tour]] command does that step too. Never repair just the number in the JSON.

The trade is extra builds for a simple check. A harmless comment in a helper can invalidate a rule. The [digest algorithm](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-digest-is) detects mix-ups. It cannot tell who built a module or prove that its code is honest. A more selective compatibility rule would need to account for embedded numbers as well as imports.

Check `what_a_rule_cannot_see_does_not_count` in [digest](https://github.com/eddieland/loxodrome-rs/blob/main/digest/src/lib.rs), `a_rule_that_does_not_fit_is_refused` in [judge_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs) and `a_rule_is_built_again_if_what_it_calls_gives_something_else` in [module.rs](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/module.rs).
