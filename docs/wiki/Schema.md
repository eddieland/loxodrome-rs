# Schema

What does `post.carries` mean, and why can a rule read it when the JSON never mentions it? In [the park](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml), `Frame.posts` names the posts. `Post.carries` declares the reverse link. The schema gives the rule both directions. Only the forward one goes in the data.

```mermaid
flowchart LR
  S[schema.toml] --> L[Layout]
  L --> J[JSON for the engine]
  L --> K[Types for your language]
```

## How do I add a word?

First decide who needs to know it. Start in the folder with `schema.toml`.

| What you mean | What to edit |
| --- | --- |
| A fact stored on the map | Add a property to `schema.toml`. Copy [`kind.Swing.seats`](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/schema.toml) for a whole number. Give the name, `holds` and `about`. For a quantity add `unit`. Use `choice` for allowed texts or `link` for one id. Supply the new data or expect gaps when it is read. |
| A helper for rules in one language | Put a function beside the schema. Follow `room` in [words.py](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/words.py), [words.rs](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/words.rs) or [words.ts](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/words.ts). Import it from the rule. Rust also declares `mod words` in [lib.rs](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/lib.rs) and tracks it in [build.rs](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/build.rs). |
| A measurement for all three languages in one schema | Declare it as in the sand example below. Implement it in the measurement module, register it, then rebuild the callers. |
| An operation every schema should have | Read **Words** in [[Engine]]. This changes the interface available to modules. |

### Add a property and use it in a helper

Here is the complete property from the playground's `schema.toml`. The name comes from the last part of the heading.

```toml
[kind.Swing.seats]
holds = "whole number"
about = "How many seats hang from the beam."
```

A swing row can now say `"seats": 2`. The helper `room` divides the length of the beam by this count. Its caller checks for zero first. An omitted count gives a gap. Choose one of the definitions below. Each uses types already imported in the playground's words file.

**Rust** in `words.rs`. Import `room` from `crate::words` in the rule and use `room(swing)?`.

```rust
pub fn room(swing: Swing) -> Known<Length> {
  Ok(swing.length() / swing.seats()?)
}
```

**Python** in `words.py`. Import `room` from `example.playground.words` and call `room(swing)`.

```python
def room(swing: Swing) -> Length:
    """The part of the beam that each seat has."""
    return swing.length() / swing.seats
```

**TypeScript** in `words.ts`. Import `room` from `"../words.ts"` and call `room(swing)`.

```typescript
export function room(swing: Swing): Length {
  return swing.length().dividedBy(swing.seats);
}
```

The playground already has these definitions. From the repository root run the line for your language to check the caller.

```bash
make try rule=example/playground/rules/swing_room.rs map=example/data/playground.json
make try rule=example/playground/rules/swing_room.py map=example/data/playground.json
make try rule=example/playground/rules/swing_room.ts map=example/data/playground.json
```

Look for the failure at `by-the-gate` and `1 times missing_value (seats)`. In [the input](https://github.com/eddieland/loxodrome-rs/blob/main/example/data/playground.json), `new-one` is the swing without a seat count. See `test_the_small_map` in [test_example.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py). [[Missing values]] explains why zero gives a different answer.

### Add one measurement for all languages

Here is the [park declaration](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml) for sand depth.

```toml
[measure.sand]
about = "How deep the sand is into which a chute leads. None if there is no sand."
takes = { chute = "Chute" }
gives = "Length"
may_be_none = true
```

[measures/lib.rs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/measures/lib.rs) lists `sand` in `kinds::make!` and defines `pub fn sand(chute: Chute) -> Known<Option<Length>>`. It reads `chute.into()?.depth()`. From the repository root run `make measures` to build the park measurements, then rebuild the rules. Each language gets a typed `sand` in its generated kinds. See [[Modules]] for the edition check.

After a change, run the `make try` line for your rule and language as in [[A tour]]. It regenerates the kinds it needs, builds the module and checks examples. For a new property add an example with it missing. Do not edit generated files. The [README](https://github.com/eddieland/loxodrome-rs/blob/main/README.md#what-there-is-on-a-map) lists other declarations.

## The layout

The layout is the resolved schema. [tables.rs](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/tables.rs) reads the TOML and [layout.rs](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/layout.rs) assigns numbers, resolves inheritance and collects units. The language printers use this layout. The engine reads its JSON. To inspect one, run this from the root.

```bash
cargo run -q --locked -p loxodrome-schema -- layout example/playground/schema.toml
```

In the layout, kinds and properties are lists. Their order assigns the numbers that can appear in a module. Swapping two properties can therefore change the schema even when the names and types stay the same.

A parent kind has no row table or kind number. In [`tests/park`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml) a net and a slide are each a frame. A rule on frames is then a rule on both.

**The check of the schema is stricter than any one language.** Names must work in all three languages. Reserved words and names that collide in camel case are refused. The `about` text becomes the comment above the generated type. Each quantity has exactly one unit that counts 1, the smallest. Values are kept in that one.

**A decimal half step can move when the unit changes.** The engine reads a row number as a binary floating-point value, multiplies by the unit factor and rounds to the nearest whole base unit. An exact half goes away from zero. For example, `500.5 um` gives 501 µm. Both `0.5005 mm` and `0.0005005 m` give a product just below 500.5 and round to 500 µm. The same happens with the opposite sign. If the decimal tie must be exact, round once in decimal before writing the row and supply `501` in `um`.

## The digest

A digest is a short name for the meaning of the layout. The engine computes it again when it opens the JSON. An old rule could otherwise read the wrong property by number. For changes to `about`, `words.py` or the bytes of a measurement, see [[Old modules and new schemas]].

## What is printed

| File | Printed by | When |
| --- | --- | --- |
| `kinds.py` | [`python.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/python.rs) | When `loxodrome.rules` loads the schema, if it differs |
| `kinds.rs` | [`rust.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/rust.rs) | By `build.rs` of the crate with the rules, in each build |
| `kinds.ts` | [`typescript.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/typescript.rs) | By `make types` |

None of them is in git. A printed file that is committed is soon an old one, and nobody sees that by looking at it.

In each language a kind is a class of its own, and a quantity is a type of its own. A weight cannot stand in for a length. The Python, Rust and TypeScript checks catch that before judgement. See `test_the_printed_classes_say_what_the_layout_says` and `test_a_layout_says_which_words_lie_beside_it` in [test_schema.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_schema.py).

**A value that nobody knows is no value in the types.** To read it ends the rule, with an exception in Python and TypeScript and with `?` in Rust. A value that can be none is in the type, as `None`, `null` or an `Option`. So the author has to say what none means, and does not have to think of what is not known.

## What the engine measures

[`engine.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/engine.toml) declares some measurements of the engine, such as `crossings`, in the same form in which a schema declares its own. They are printed with each schema. They are no part of its digest. If a schema declares one with the same name, its own is printed instead. How a schema gets measurements of its own is on the page [[Modules]].

## What would break it

- **A printer that reads something that the layout does not have.** Then two languages can have two meanings for one schema.
- **Something new in the layout that a rule can see, and that the digest leaves out.** Old modules would go on with old numbers. The test `what_a_rule_cannot_see_does_not_count` has the list of what may be left out.
- **A default that is new.** What is false or empty does not count in the digest. So a new name in the layout may only be written where it says something other than before.
