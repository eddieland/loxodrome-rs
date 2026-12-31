# Module checks

Which changes to `schema.toml` require a rebuild? Try two edits to the playground. Improve the description of `seats`. Then change a choice in `age_group`. Only the second changes what a rule can observe.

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
| A limit for a run | Use a permitted profile override. Its `version` refers to the rule. A mismatch stops that rule. Examples keep the settings from the build. |

The project supports one current contract. Regenerate maps and rebuild modules after a breaking change. Update consumers to use the current report fields.

The engine reads format 4 rules and older format 3 rules. Schema layouts and measurements use format 3 with core revision 3. It refuses unknown fields in a rule declaration. `words_of_core` identifies the meaning of the engine operations. The host must offer every import the module uses.

Rebuild the layout, rules, measurements and hosts together for survey windows and scoped emissions. Cut fresh plans. Rebuild after changing a geometry type, required flag, survey unit, vertical datum or validation severity.

## Recover a refused build

Look up the `code` beside the explanation in `stopped`. A changed
playground layout gives `M005`. Changed words give `M006`. Run
`lox help M006` to see an example and the repair. For a source check,
read `cli.problems[].code`. A change to the wording leaves the
[code](https://github.com/eddieland/loxodrome-rs/blob/main/docs/codes.md) alone.

Read the refusal in [rule.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rule.rs). Start with the schema and helper files the program actually opened. Rebuild the measurements first, regenerate the layout with those editions present, then rebuild the calling rules and check their examples. In the park, `make measures` builds the measurements. The [[tour|A tour]] command does that step too. Never repair just the number in the JSON.

The trade is extra builds for a simple check. A harmless comment in a helper can invalidate a rule. The [digest algorithm](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-digest-is) detects mix-ups. It cannot tell who built a module or prove that its code is honest.

Check `what_a_rule_cannot_see_does_not_count` in [digest](https://github.com/eddieland/loxodrome-rs/blob/main/digest/src/lib.rs), `a_rule_that_does_not_fit_is_refused` in [judge_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs) and `a_rule_is_built_again_if_what_it_calls_gives_something_else` in [module.rs](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/module.rs).
