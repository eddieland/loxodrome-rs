# What does a compiled rule expect of a schema?

**Allow new columns. Stop before judging a new population.** This proposal is for one trusted team releasing rules and schemas on different days, on the same engine. [Today](wiki/Old-modules-and-new-schemas.md) adding a paint column to Frame forces a rebuild. Changing what `age_group` means in `about` slips through.

Take [post.near](../tests/park/rules/post_near.ts). Its code measures a distance. Its [settings](../tests/park/rules/post_near.toml) allow 500 mm, or 200 mm for toddlers. The host checks both ends of the link. At 300 mm, a new group can pass by accident. A new Swing under Frame gets judged immediately. Every slide example can still pass.

## What belongs in the module?

Keep the digest to verify the layout itself. Replace the rule’s demand for that digest with [facts the new layout must supply](schema-changes.md).

- For each **kind**, record its name, ancestry and the exact concrete kinds judged, followed or searched. Include the drawing used for a default pin.
- For each **property**, record declaring kind, name, type, `may_be_none`, `required`, quantity, units and conversion factors. For drawings include shape, height policy, vertical unit, datum and CRS. Keep validation severities for notes.
- Record the full set of **choices**. An author could ask the compiler to check “I handled every choice” by requiring explicit cases. An `else` cannot prove future choices safe.
- For a **link**, record direction, one or many, minimum count, targets and the source of a reverse link. Include the ordered exception selectors, their presence **or absence** at each end and the links through enclosing places.
- To catch changes of **meaning**, compare each used `about` even when the digest matches. Initially refuse copy edits too. Nobody can detect a change the publisher never records. Give a new meaning a new name.

## How the compiler finds out

[Python](../compiler/src/lib.rs) and [TypeScript](../typescript/read.mjs) share a generator. It imports property numbers and kind masks by local index and records their names. The loader resolves those names anew. Extend `code.used` across helpers and branches while types still identify owners, drawings and conversions. Check `reads` against imports, but remember that `text_of` alone names no column. Add what the host reads for subjects, settings, limits and inputs. A trace of examples alone would miss untaken branches.

Keep helper digests and measurement editions. [Open measurements](../digest/src/module.rs) already check signatures and units without requiring one layout. A schema-bound measurement must itself fit. Where reads are uncertain, require the full original layout including meanings.

Rust costs more. [Generated accessors](../schema/src/rust.rs) embed slots and `Thing::KINDS`. Generate named getter imports. Have [finish](../schema/src/module.rs) collect those left after linking and rewrite calls as reads of immutable WebAssembly globals. This changes link checks, nearby searches and measurement conversions. Test every host. Keep local indices for gaps, bind choice texts per map and refuse masks beyond 64 bits.

## What to borrow

[Avro](https://avro.apache.org/docs/1.12.0/specification/#schema-resolution) resolves writer fields against the reader by name. Skip extras. A reader default for a missing field or unfamiliar symbol could hide missing evidence. [Protocol Buffers](https://protobuf.dev/programming-guides/proto3/#unknowns) preserves unknown binary fields. In a test with `Empty`, bytes `08 07` survived in binary but became `{}` in JSON. Reusing a tag can silently reinterpret old data.

[Iceberg](https://iceberg.apache.org/spec/#column-projection) keeps field IDs through renames and reordering. [Parquet](https://github.com/apache/parquet-format/blob/master/src/main/thrift/parquet.thrift) IDs are optional. Files without them may need a name mapping. Start with names and refuse renames.

[TypeScript](https://www.typescriptlang.org/docs/handbook/type-compatibility.html) accepts extra members on compatible variables. Two numbers can still use different units. WebAssembly components use [WIT](https://component-model.bytecodealliance.org/design/wit.html) to name typed imports. An instance can supply extra exports, but extending a variant can break type matching. Check imports at load and keep choices closed.

## Try the park

Run from the checkout with the [usual tools](../CONTRIBUTING.md).

```sh
node sketch/expectations/park.mjs
node sketch/expectations/park.mjs target/expectations/choice.toml target/expectations/rules
```

The [sketch](../sketch/expectations/park.mjs) builds Python `frame.support`, TypeScript `post.near` and Rust `post.load` once. After adding paint and Lamp and swapping properties and kinds, all 20 examples pass in both orders. Findings and gaps match. The [adapter](../sketch/expectations/fit.mjs) uses format 0 so ordinary hosts refuse it. Its hand-written Rust translation covers only `post.load`.

Try `grown`, `severity`, `choice`, `child`, `meaning` or `no-post-age` in the second command. Each file gets **fits**, **look at it** (fits with a note) or **build again** and a reason. Any refusal exits 1. Removing Post’s age group stops TypeScript on the selector and Rust on an example. Python still fits.

Use the same check at load. Bind the accepted declaration in memory, run examples with build defaults and refuse a mismatch or trap before judging. Check overrides separately and refuse uncovered selectors.

## Is it worth it?

The sketch adds 0.9–1.4 kB per module. In one Node 24 run, opening all three and checking examples took 39 ms on the grown schema against 28 ms for today’s modules on the original. Judging [the tiny park](../tests/park/results.json) took about 0.4 ms either way. These are warm medians from `node sketch/expectations/park.mjs --time`. The sample is too small to predict throughput.

Index the layout once, then check each rule’s facts and examples at load. Imported globals avoid the sketch’s extra Rust lookup per read.

**Rebuild together when you can.** Seconds per rule buy a simpler loader. Rebuilding can still preserve the wrong `else`. For independent releases, first compare the previous build’s expectations with the proposed schema in CI. Keep the digest check in production until every read is covered.

Before first publication, settle how the `rule` section identifies a field and its meaning, which sets must match exactly, how imports and gaps are numbered and how to request an exact layout. Change the format across hosts together. Leave out aliases, permanent IDs, guessed defaults, automatic conversions and cross-engine compatibility.
