# Would the old park rules still work?

The oldest schema stopped the whole build. After that, every source that
built then still builds. Nine files needed new expectations in each of
the two snapshots just after the schema changed.

We rebuilt each snapshot twice. First with its own checkout, then with
`f84c645`. No edits to sources, examples, settings or schema. We counted
files, including deliberate failures. Each cell reads **Python / TypeScript /
Rust**. The first mainline commit after noon on 27 December was `94f80f0`
at 12:33 UTC−05.

| Park at | Files | Compile | Examples pass | Same outcomes | Same with no stops | Same on broken links |
| --- | --- | --- | --- | --- | --- | --- |
| `121e973` | 19 / 22 / 20 | 0 / 0 / 0 | 0 / 0 / 0 | — | — | — |
| `76193ee` | 19 / 22 / 20 | 19 / 21 / 20 | 16 / 16 / 14 | 19 / 21 / 20 | 19 / 19 / 18 | 7 / 9 / 8 |
| `5a7da93` | 19 / 22 / 20 | 19 / 21 / 20 | 16 / 16 / 14 | 19 / 21 / 20 | 19 / 19 / 18 | 7 / 9 / 8 |
| `b90bac5` | 27 / 30 / 28 | 27 / 29 / 28 | 27 / 27 / 25 | 27 / 29 / 28 | 26 / 26 / 25 | 27 / 29 / 28 |
| `94f80f0` | 27 / 30 / 28 | 27 / 29 / 28 | 27 / 27 / 25 | 27 / 29 / 28 | 27 / 27 / 26 | 27 / 29 / 28 |
| `8eed8a8` | 28 / 31 / 29 | 28 / 30 / 29 | 28 / 28 / 26 | 28 / 30 / 29 | 28 / 28 / 27 | 28 / 30 / 29 |

**Same outcomes.** We ran even the modules whose examples
failed. The ordinary judge sets those aside. We compared every park JSON
map at that revision. Six maps, then seven from `b90bac5`. We compared
keys with repeats, subjects, places, readings, limits, severity, gaps with
reasons, absent columns, trial status and stops. An unchanged stop counts
as the same outcome. It proves no pass. We also checked passing keys from
`5a7da93`, when both hosts could record them. We excluded schema findings
shared by every rule, wording and build metadata.

## What broke and the smallest repairs

- **Schema and map interface, `76193ee`.** All of `121e973` stops before
  compilation. Add `crs = "OGC:CRS84"`. Replace shape `is` with a required
  geometry field with `holds` and `about`. Use `polygon` for area and
  `line_maybe_z` with unit and datum for Chute. Drop `is = "none"`.
  Keep inheritance. Move map `at` to geometry, wrap polygon rings in
  `shell` and put heights on vertices. Give the map its CRS too.
- **Source and drawing interface, same commit.** In a separate diagnostic
  with the new schema and measures, all three languages lost
  `place.height()` in `chute_ends`, `chute_enters`, `chute_grade`,
  `chute_run` and `chute_steep`. Use `chute.geometry.height_at(place)`
  (TypeScript `heightAt`, Rust `geometry().height_at(place)?`).
  Make the custom `drops` take Chute. In Python drawings pass positions
  as the third argument or give `geometry=` with heights on vertices.
  This also affects `chute_drops`, `chute_shade`, `post_clear`, `slide_late`
  and `slide_total`. The zero-length line in `chute_grade` now fails
  validation. Expect `schema` in place of `arithmetic`.
- **Changed meaning, `2b7254e`.** In `121e973` the lone post in `post_load`
  and `post_passage` expected `missing_link`. Examples now supply empty
  source tables. Remove that expected gap. On a map supply `[]` only
  when the table is known empty.
- **Example interface and corrected pass, `f5b1c72`.** Through `5a7da93`,
  in all languages, change `missing_thing` to `schema` in `chute_ends`
  and `post_near`. A complete drawing now records the broken link.
  In `net_tested` the absent corner could affect an exception. Add
  `no_verdict("N", "schema")` (`noVerdict` in TypeScript) to the example
  that used to pass. No change to those judges.

**Broken links, separately.** We also ran [one new map](../bench/history/dangling.json)
with three missing targets. Before `f5b1c72` a bad link could hide a
whole row. Now only reads that need it give a gap. This fixes unwarranted
gaps in `chute_drops`, `chute_grade`, `chute_run`, `chute_shade`, `chute_steep`,
`post_clear`, `post_load`, `post_near`, `post_passage`, `post_room`, `post_rope`,
`slide_late` and `post_stops` where present. No source edit. Keep the schema
findings. Expect the independent verdicts, including findings from
`chute_run` and `slide_late`.

**Controls.** In every original build one source and five example sets
already failed. The compiler refused `slide_early.ts`
(calls a measurement before judging). Write the expected number literally.
`post_doubles` and `post_stops` in TypeScript and Rust deliberately overflow
or index an empty list. Bound the doubling and guard the index.
`post_keeps.rs` deliberately remembers calls. Remove its counter. Keep
these tests broken in the park.

**A mistake in the source.** On `say-more.json`, `slide_offset` at
`b90bac5` already stopped in all three languages. Repeated links emitted
one key twice. Remember each post and emit once, as in `94f80f0`.

**Files.** No separate rule TOML failure. Keep the numeric key paired with
its source. We always rebuilt generated kinds, measurement libraries and
Wasm. No claim about loading an old module.

To repeat on Linux with the checkout tools, run `pnpm install`, then
`bash bench/history/run.sh` in a fresh checkout with history. The script
runs trusted historical code. Reports go under `target/history`.
