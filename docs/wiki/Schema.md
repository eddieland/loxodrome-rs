# Schema

For the map header, named geometry, survey heights and profiles start with [a park slide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md). Every map and edit declares `OGC:CRS84`, longitude before latitude.

What does `post.carries` mean, and why can a rule read it when the JSON never mentions it? In [the park](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml), `Frame.posts` names the posts. `Post.carries` declares the reverse link. The schema gives the rule both directions. Only the forward one goes in the data.

Forward lists preserve written order and repeats. If frame Z names P twice
and frame A names it once, P carries two distinct frames. The reverse list
gives A then Z in ascending map ID byte order, even if Z came first.
Renaming a frame can change which one a rule sees first.

Declare `links = "Frame"` when Net and Slide inherit `Frame.posts`.
Naming Net alone still resolves the shared forward column in 0.1.x.
The engine includes slides and needs coverage for both tables. A generated
accessor expecting only nets can reject a slide as `missing_thing`.

Use `incoming(post, Post.carries)` in Python or TypeScript and
`incoming(post, Post::CARRIES)?` in Rust to get Z, Z, A if both frames
are in that order in the same table. See [which row came first](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#which-row-came-first).

## How do I add a word?

Check what a rule can already call with `lox find . --words crosses itself`.
The measurements include generated functions such as `own_crossings`,
custom declarations and Python methods even when no rule calls them.
Only measurements with usable inputs appear. For example, a point alone
cannot cross itself. For an example of `height_um`, the compiler records
whether the rule called it on `Surveyed` or `MaybeSurveyed`. With
`[quantity.Angle]`, try `lox find . --words angle between two directions`.
The catalogue can show `angle_between` before any rule calls it. An example
needs a recorded call to the helper. The same applies to `turns` on lines.
See [Find a measurement](https://github.com/eddieland/loxodrome-rs/blob/main/docs/python/write.md#find-a-measurement).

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

A swing row can now say `"seats": 2`. Regenerate the kinds using the `make try` command below. Read the field in the rule as `swing.seats` in Python or TypeScript and as `swing.seats()?` in Rust, including when calling a helper. The helper `room` divides the length of the beam by this count. Choose one of the definitions below. Each uses types already imported in the playground's words file.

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

In Python the rule body in `rules/swing_room.py` uses the property in a guard and then calls the helper. The first read of an omitted count ends the judgement with a gap.

```python
def swing_room(swing: Swing) -> Measured:
    if swing.seats == 0:
        return Measured.nothing()
    return Measured(room(swing))
```

Add a gap case to the rule's examples when you add a property it reads. In this case `draw_swing` leaves the `seats` field out when its third argument is `None`.

```python
Example("Nobody counted the seats", [draw_swing("A", m(1), None)], no_verdict("A", "missing_value"))
```

The playground already has this property, rule and example. From the repository root run the line for your language to see the result.

```bash
make try rule=example/playground/rules/swing_room.rs map=example/data/playground.json
make try rule=example/playground/rules/swing_room.py map=example/data/playground.json
make try rule=example/playground/rules/swing_room.ts map=example/data/playground.json
```

Look for the failure at `by-the-gate` and `1 times missing_value (seats)`. In [the input](https://github.com/eddieland/loxodrome-rs/blob/main/example/data/playground.json), `new-one` is the swing without a seat count. See `test_the_small_map` in [test_example.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py). [[Missing values]] explains why zero gives a different answer.

To try adding a property, use a disposable checkout and make these edits to the Python playground:

1. Copy the `[kind.Swing.seats]` table in `example/playground/schema.toml` to a new table named `[kind.Swing.seats_in_use]`, with its own `about` text.
2. In `example/playground/words.py`, divide by `swing.seats_in_use` in `room` and write `values["seats_in_use"]` in `draw_swing`. In `rules/swing_room.py`, change the zero check to read `swing.seats_in_use`. In its `EXAMPLES` list, change the explicit `seats=5` on the bent beam to `seats_in_use=5`. The examples that call `draw_swing` use the new field through that helper, including the case that omits it.
3. In `example/data/playground.json`, add `"seats_in_use": 3` to `by-the-oak` and `"seats_in_use": 2` to `by-the-gate` and `small-one`. Leave it out of `new-one`.
4. Run the Python `make try` line again. The failure moves to `by-the-oak`, and the summary reports `1 times missing_value (seats_in_use)`.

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

After a change, run the `make try` line for your rule and language as in [[A tour]]. It regenerates the kinds it needs, builds the module and checks examples. For a new property add an example with it missing. Do not edit generated files. The [geometry guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#what-there-is-on-a-map) lists other declarations.

## The first link

Use `required = true` on a forward `link` or `links` to require one written id.
An omitted or empty list rejects the row with `schema.required_link`.
Only omission leaves incoming links uncertain. The separate list minimum
`at_least` applies on reads. Following even the first entry needs all targets
of the list. See [[Missing-values]] for coverage.

## The layout

The layout is the resolved schema. [tables.rs](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/tables.rs) reads the TOML and [layout.rs](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/layout.rs) assigns numbers, resolves inheritance and collects units. The language printers use this layout. The engine reads its JSON. To inspect one, run this from the root.

```bash
cargo run -q --locked -p loxodrome-schema -- layout example/playground/schema.toml
```

In the layout, kinds and properties are lists. Their order assigns the numbers that can appear in a module. Swapping two properties can therefore change the schema even when the names and types stay the same.

A parent kind has no row table or kind number. In [`tests/park`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml) a net and a slide are each a frame. A rule on frames is then a rule on both.

Use the names in the current schema. When a name changes, update the maps, profiles and rules together. A property outside the schema rejects its row, since ignoring a spelling mistake could change a verdict. An unknown kind refuses the snapshot. A newer schema may change which rules or reverse links cover a whole table. See [[Engine]].

**The check of the schema is stricter than any one language.** Names must work in all three languages. Reserved words and names that collide in camel case are refused. The `about` text becomes the comment above the generated type. Each quantity has exactly one unit that counts 1, the smallest. Values are kept in that one.

A column holding Duration, AreaSize, Speed, Slope or Angle can use the
[default units](https://github.com/eddieland/loxodrome-rs/blob/main/docs/units.md).
An explicit quantity table takes precedence. The reader includes default
tables used by columns and measurement signatures in the layout. For a
rule alone it supplies missing tables after checking the layout digest.
That keeps the serialized layout of existing maps unchanged.

**A decimal half step can move when the unit changes.** The engine reads a row number as a binary floating-point value, multiplies by the unit factor and rounds to the nearest whole base unit. An exact half goes away from zero. For example, `500.5 um` gives 501 µm. Both `0.5005 mm` and `0.0005005 m` give a product just below 500.5 and round to 500 µm. The same happens with the opposite sign. If the decimal tie must be exact, round once in decimal before writing the row and supply `501` in `um`.

## Check a map before loading it

Run `lox json-schema tests/park` from the checkout root. The root schema
checks a snapshot. The entries in `$defs` check individual rows.
[The Rust printer](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/json_schema.rs)
works from the resolved layout. Its tests compare a Draft 2020-12 validator
with the engine, including validation findings on maps that open successfully.
A clean load must pass. Only the loader checks repeated ids, link targets, extent,
lines without two distinct places, and quantities after conversion.
See [editor and Python examples](https://github.com/eddieland/loxodrome-rs/blob/main/docs/json-schema.md).

## The digest

A digest is a short name for the meaning of the layout. The engine computes it again when it opens the JSON. A mismatch could make a rule read the wrong property by number. For changes to `about`, `words.py` or the bytes of a measurement, see [[Module checks]].

## What is printed

| File | Printed by | When |
| --- | --- | --- |
| `kinds.py` | [`python.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/python.rs) | When `loxodrome.rules` loads the schema, if it differs |
| `kinds.rs` | [`rust.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/rust.rs) | When Cargo runs the build script of the crate with the rules |
| `kinds.ts` | [`typescript.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/typescript.rs) | By `make types` or when `make try` builds a TypeScript rule |

None of them is in git. A printed file that is committed is soon an old one, and nobody sees that by looking at it.

Python keeps each imported module under its name, such as `words` or `rules.post_near`. Two projects can have different files of the same names, for example in one notebook. When `Use` or `schema_at` opens the second one, the loader sets aside what it imported for the first. It comes back, as the same objects, when the first is opened again. A module that you imported yourself stays where it is, and the loader refuses a second project that needs the name for another file. Only `kinds` with the same text serve both.

Open the second project in a Python of its own in these cases, which the loader does not cover. An old rule that imports inside a function gets the file of the project opened last. Two projects opened from several threads at once can mix their modules. Pickle does not find the classes of the project that is not in place. A library folder that `words.py` adds to `sys.path` stays there for both projects. See [test_two_projects.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_two_projects.py).

Each language gives kinds and quantities distinct types. A weight cannot stand in for a length. The Python, Rust and TypeScript checks catch that before judgement. See `test_the_printed_classes_say_what_the_layout_says` and `test_a_layout_says_which_words_lie_beside_it` in [test_schema.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_schema.py).

**A value that nobody knows is no value in the types.** To read it ends the rule, with an exception in Python and TypeScript and with `?` in Rust. A value that can be none is in the type, as `None`, `null` or an `Option`. So the author has to say what none means, and does not have to think of what is not known.

## What the engine measures

[`engine.toml`](https://github.com/eddieland/loxodrome-rs/blob/main/schema/src/engine.toml) declares some measurements of the engine, such as `crossings`, in the same form in which a schema declares its own. They are printed with each schema. They are no part of its digest. If a schema declares one with the same name, its own is printed instead. How a schema gets measurements of its own is on the page [[Modules]].

## What would break it

- **A printer that reads something that the layout does not have.** Then two languages can have two meanings for one schema.
- **Something new in the layout that a rule can see, and that the digest leaves out.** A module could read the wrong property. The test `what_a_rule_cannot_see_does_not_count` has the list of what may be left out.
- **A default that is new.** What is false or empty does not count in the digest. So a new name in the layout may only be written where it says something other than before.
