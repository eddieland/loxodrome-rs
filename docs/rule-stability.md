# What can I rely on in a rule?

Keep source, settings, schema and examples together. A 0.1.x engine loads
0.1.0 layouts, rules, measurements and kept runs without a rebuild.
The [park comparison](rule-history.md) shows why. A stable promise can change.
It takes a [frozen test](../tests/frozen), a [change note and a repair](rule-changes.md).
Run `lox upgrade FOLDER` to preview mechanical edits.

## Stable

| Keep | Meaning |
| --- | --- |
| `schema.toml` | `name`, `version`, `crs = "OGC:CRS84"`, `kind`, `about`, `is` for inheritance. A field has `holds`, `choice`, `link` or `links`. Keep `unit`, `required`, `may_be_none`, `at_least` and `reverse`. Keep `yes or no`, `whole number`, `Length`, `point` and `line` geometry. Map positions are longitude then latitude in integer nanodegrees. |
| `rules/NAME.py`, `.ts` or `.rs`, optional `rules/NAME.toml` for Python | One rule per file. Keep `id`, `version`, the subject or link (`each`), `limit`, `judge` and `examples` (Python `EXAMPLES`). Settings give the named whole number, `why`, `severity` (`error`, `warning`, `info`), `range` and `trial`. A trial reports separately. |
| Values | A missing field is unknown. Where allowed, null means known absence. An empty list is supplied. A missing table is unknown on a map. Examples supply empty tables. A gap proves no pass. |
| Links in 0.1.x | Forward lists preserve order and repeats. A reverse property gives each source once in ascending map ID byte order. |
| Limits | By default, round a length to the unit in the limit name before comparing. Counts are whole. At most and at least pass on equality. Below and above fail on equality. |
| Examples | Draw metres east then north. Check the measured value, place and comparison key on failure. Expect a reason for a gap. A broken target on a complete map can give `schema`. |

For Python, write the integer `value`, `why` and optional `range` on the
limit and `severity` and optional `trial` on `@rule`. You can rely on those
literal arguments and on the same answers with a [separate file](settings-decorator.md).
Existing files stay supported without warnings or an end date.
Write values directly in the decorator. Use a file for [shared numbers](numbers.md#share-a-number).
Choose one source for all settings. `lox upgrade` leaves them in place.

Keep these imports and calls for those uses. Get the declared kinds and fields
from generated `kinds`. See [the park](../tests/park/rules) for each spelling.
Return a measurement to compare it.
Use the empty result to skip a comparison. Use `at` for the place and `show`
for extra positions.

| Python `loxodrome.rules` | TypeScript `loxodrome/rules` | Rust `loxodrome_rules` |
| --- | --- | --- |
| `rule`, `Measured`, `.at`, `.show`, `.nothing` | `rule`, `value`, `at`, `show`, `null` | `rules!`, `Rule::new`, `Judged`, `measured`, `.at`, `.show`, `nothing` |
| `AtMost`, `AtLeast`, `Below`, `Above` | `atMost`, `atLeast`, `below`, `above` | `AtMost`, `AtLeast`, `Below`, `Above` |
| `Length`, `mm`, `meters` | `Length`, `mm`, `meters` | `Length`, `mm`, `meters` |
| `Drawn`, `draw`, `Example`, `fails`, `no_verdict` | `draw`, `example`, `fails`, `noVerdict` | `Example`, `::draw`, `.with`, `example`, `.fails`, `.no_verdict` |

**Gaps.** Keep `missing_value` for an omitted value, `missing_link` for an
unknown or short list or absent link, `missing_table` for a required read
of an omitted table, and `schema` for a rejected read with a schema cause.

**Commands.** Keep `lox judge FOLDER --map FILE --json`. In priority order,
exit 2 means usage or setup, 3 a refused map, 1 a rule set aside, 4 findings,
0 otherwise. Once a trial loads, its findings and stops appear in `tried`
and do not affect the exit code. A file that fails to build goes in the
main `stopped` list even if its settings say `trial = true`.
Keep `findings`, `gaps`, `stopped`
and their counterparts in `tried`. A rule finding gives `rule`, `key`,
`subjects`, `measured`, `unit`, `severity`, `limit.value` and `at`
(`lon_ndeg`, `lat_ndeg`). A finding on kinds without drawings can now
give `at: null` with `no_place: true` where the rule used to stop.
Check for coordinates before plotting and keep the finding in lists.
A gap gives `rule`, `key`, `subjects`, `reason`
and `about`. Keep repeated keys. Join escaped subject ids with `/` after the
rule id for a single subject or link.
See [escaping and schema findings](results.md).
Keep `lox check FOLDER`, `lox compile FILE --out FILE.wasm` (writes
`schema.json` beside the module) and `lox try FILE` for Python.
Zero means success. Read diagnostics on failure.

## Rules written for 0.1.1

A rule that returns `Measured` builds on 0.2.0 without an edit and gives the
same answers. Its new module has format 4, so update every host first.
To write it as a plain check, see [old and new side by side](rewrite-0.2.md).

## Python 3.10 and 3.11

Version 0.2.0 needs Python 3.12 or newer. On 3.10 or 3.11 do one of these.

- **Stay on 0.1.x.** Keep `loxodrome>=0.1.1,<0.2` in your project. Those
  versions remain on PyPI.
- **Raise Python.** In a uv project set `requires-python = ">=3.12"` in
  `pyproject.toml`, then run `uv python pin 3.12` and `uv sync`. This step
  alone needs no edit to your rules. You can take it on 0.1.1 first, because
  that version already runs on 3.12 to 3.14.

## Repaired wrong pass in 0.1.1

A search could pass after skipping a neighbour with no drawing. Even in
a 0.1.0 module, `near` and `near_if_covered` now keep breaches among
drawn neighbours and give a single `missing_value` gap naming an undrawn
neighbour in place of a pass or empty answer. A coverage window cannot
locate that neighbour. A replay can therefore disagree with a kept pass.
A minimum count uses only the matches found, so a finding of “0, at least 1”
can stand even if an unlocated neighbour might have been within reach.
Choose `near_drawn` explicitly for a rule about the surveyed subset.

A search centred on an undrawn place could also stop the entire rule.
In both old and new modules it now gives a gap on the emission that
needs that place. Other targets keep their results. A place from an
earlier judgement still stops the rule.

The engine checks a 0.1.0 module's built-in examples as originally
compiled so it can still load. Judging the very same rows as a map
applies the repair. Old modules still read omission and null alike. If the
first subject lacks its optional drawing and the rule gives no explicit
pin, a finding still stops an old module. New builds on schemas with optional drawings
distinguish omission from null and give a gap for a missing automatic
pin. The [module declaration](../contract.md#package-and-engine-versions)
tells hosts which behaviour to use. Both use core revision 3.

## Expect change

- Module bytes, imports and budgets can change on a new build.
  For Python `any()` and `all()` and TypeScript `.some()` and `.every()`,
  the compiler now reads the list before it initializes the result.
  This changes the order of local variables and can change Wasm bytes
  even in rules without [text tests](../RULES.md#text-on-notices).
  With a missing link list, `any()` and `.some()` can take 72 guest steps
  where they used to take 74.
- A release changes the version of the crates that [your own measurements](geometry.md#measurements-for-all-three)
  are built from, and so their bytes. When you rebuild the measurements, rebuild the rules that call them too.
  Rules that call none need nothing. Modules you do not rebuild keep working together.
- Replaying a run kept by 0.2.0 or earlier says `Different engine (saved 0.0.1, now …)`. The number alone changes no answer. Those releases all called their engine `0.0.1`, and now it has the number of the release.
- Some [exit codes changed since 0.2.0](command.md#changed-since-020), mostly because a file in `rules/` is no longer passed over without a word.
- Expect better validation, different answers at rounding edges and fixes to
  false passes. Review affected examples before accepting a new answer.
  - **Whole decimal heights.** In 0.1.0 a raw height of `2000.0` in a
    millimetre survey could give an example a `schema` gap. It now means
    the same as `2000`. If a saved module expects that gap, the rule
    stops when its examples run. [`lox replay`](keep.md#check-the-replay)
    exits 1 with `Different answer`, lists `stopped` and names the example
    and height, for instance `Whole decimal heights are now valid (2000.0 mm)`.
    Replay worked. Change the example to expect the result for `2000`,
    rebuild the rule and keep a new run. Leave the original archive intact.
  - **Whole decimal coordinates and survey boundaries.** As for heights,
    a whole decimal now counts as an integer in a position or a survey
    boundary. For example, `-15000.0` in `covers.shell` means `-15000`
    nanodegrees. A map rejected at the boundary (exit 3) can now yield
    findings (exit 4), and gaps for invalid positions can disappear.
    Judge these maps again.
  - **Whole decimals in settings and profiles.** A TOML limit of
    `2000.0` now means the same as `2000` in a rule's settings or a
    profile. Where 0.1.0 refused it (exit 1), `lox judge` now gives a
    verdict. No edit is needed. Rerun any judgement that was refused.
  - **Fractional heights in Python examples.** A 0.1.0 module with
    `Length.of_base(2000000.25)` as a height still replays with the old
    rounding to 2000 mm. Rebuilding stops at the example because the
    survey needs whole millimetres. Write `mm(2000)` for that height.
  - **Repairs on an edited map.** In 0.1.0, replacing an invalid choice
    or an out-of-range coordinate with a valid row using Rust’s `Map::add`
    could leave the old finding and list the repaired subject twice.
    Replacing a target of the wrong kind could leave its source refused.
    Finish the typed edits with `Map::connect`. The engine now drops the
    old rejection and checks the links again. `Map::subjects` lists each
    repaired row once. Recheck maps judged after such edits with 0.1.0.
  - **[Repaired wrong pass](geometry.md#when-siblings-share-a-forward-field).**
    With `links = "Net"` and `reverse = "posts"` on `Post.carries`, 0.1.0
    scanned both Net and Slide for `Frame.posts` but checked only Net's
    coverage. Replaying a saved pass can now give `outside_coverage` about
    `slide`. An empty window cannot rule out slides beyond it. If you have
    the complete `slide` table, send it (even if empty) and set
    `covers.kinds.slide` to `"world"`. To accept both kinds, declare
    `links = "Frame"`. Both tables still need coverage.
- Ignore extra JSON fields. Wording, order, text output, timings and digests
  can change. Private names, names beginning with an underscore, implementation
  modules and Rust `printed` items can change. This includes `engine_word`,
  `link`, `reverse`, `value` in Python and `is`, `run`, `say`, `stamp`,
  `Native`, `Json` in Rust.

## Experimental

These work today. Keep examples if you depend on them.

- **[Incoming occurrences](geometry.md#which-row-came-first)** in all
  three languages. `incoming` counts repeated entries separately and
  follows the live order supplied to each table.
- **[Exact comparison](numbers.md#full-readings).** Opt in per limit
  with `exact` in the rule or `[comparison]` in its settings. The engine
  compares the full reading and keeps the named unit in reports.
  The optional `.within(...)` tolerance applies only to an example's
  expected measurement. It never changes the verdict.
- **[Text tests](../RULES.md#text-on-notices).** Free text fields, substring,
  prefix and suffix tests and their 4096-byte limit.
- **[Lines through places](python/write.md#join-places).** Rust
  `line_through`, Python `line_through` and TypeScript `lineThrough` give
  `too_short` for a path that collapses to one plan point. Rust's
  `AnyLine::through` keeps its 0.1.0 behaviour, including accepting such
  paths. If you need only a single place, use it directly.
- **Remaining imports.** All other public methods and fields,
  other public imports from the rule libraries, helper support and declaration options such as
  `reach`, `horizon` and `numbers` are experimental. This
  includes these exports from the three rule libraries.

  | Library | Experimental names |
  | --- | --- |
  | All three | `Area`, `Line`, `Point`, `Thing`, `Place`, `Ground`, `GeoPoint`, `GeoLine`, `GeoLineZ`, `GeoLineMaybeZ`, `GeoPolygon`, `Surveyed`, `MaybeSurveyed`, `Profile`, `ProfileSwing`, `Reading`, `near`, `heights`, `logarithm` |
  | Python and Rust | `Band`, `NoVerdict`, `height_above`, `is_drawn`, `near_drawn`, `near_if_covered`, `nearest_gap`, `paired_gap`, `square_root` |
  | Python | `Input`, `Links`, `line_through`, `Quantity`, `Schema`, `SchemaError`, `also`, `emit`, `measurement`, `position`, `setting` |
  | TypeScript | `Quantity`, `Reason`, `Kind`, `Link`, `Value`, `Limit`, `Measured`, `Judged`, `Rule`, `Position`, `Drawn`, `Expected`, `ExampleCheck`, `Example`, `noVerdictOn`, `lineThrough`, `isDrawn`, `nearDrawn`, `nearIfCovered`, `band`, `input`, `setting`, `also`, `emit`, `squareRoot`, `northUp`, `nearestGap`, `pairedGap`, `heightAbove` |
  | Rust | `Text`, `TextPattern`, `line_through`, `Side`, `WithSurvey`, `Judge`, `Measured`, `checked_round`, `divide`, `Drawn`, `Destination`, `Known`, `Reason`, `AnyArea`, `AnyLine`, `AnyPoint`, `AnyThing`, `Value`, `Limit`, `Number`, `input` |
  | Generated measurements | `Angle`, `turns`, `angle_between`, `angleBetween` with the angle table, `place_along`, `length_before`, `direction_deg`, `line_direction_deg`, `vertex_turn_deg`, `turn_deg`, `left_of`, `border_distance`, `border_nearest`, `nearest_pin`, `crossings`, `own_crossings`, `placeAlong`, `lengthBefore`, `directionDeg`, `lineDirectionDeg`, `vertexTurnDeg`, `turnDeg`, `leftOf`, `borderDistance`, `borderNearest`, `nearestPin`, `ownCrossings` and custom measures |

- **Experimental Python settings.** The spelling of `When`, extra numbers,
  band ends, `mm(…)` in settings and `when` may change.
- **Other TOML.** In the rule file, `when`, `numbers`, `value`, `except`,
  `where`, `any`, `off`, nested overrides and shared references.
  In the schema, `limits_by`, `quantity`, `units`, `shared`, `of`, `value`,
  `range`, `why`, `measure`, `takes`, `gives`, `list`, `datum`, `severity`,
  `height_severity`, polygons and heights. All profile keys and `budgets.toml`
  (`times`, `why`).
- **Other reasons.** `missing_thing`, `unknown_incoming`, `outside_coverage`,
  `missing_height`, `too_short`, `not_in_data`, `beyond_reach`, `arithmetic`,
  `cannot_measure`, `horizon` and `owner_not_selected`. Piece jobs can also
  say `missing_piece`, `missing_reply`, `missing_rows`, `unchecked_reads`,
  `unplanned_read` and `stopped`.
- **Other outputs.** Every remaining report field, including `cause`, schema
  findings, `problems`, `notes`, `not_in_data`, `missing_tables`, `passed`,
  `builds`, `map_digest`, bound and limit details. All unlisted commands,
  flags, JSON formats and exit codes. This includes folder forms of
  [compile and try](many-rules.md), build reuse, source diagnostics
  and how `make judge` accepts 4.

## Should 0.2.0 change the reverse default?

- Keep distinct sources in ID order and leave `incoming` opt-in.
- Counting repeats could turn a `post.load` pass into a finding.
- Changing the first side can move the pin in `post.strip`.
- Row order can change between exports of the same survey.
- A switch would need a new core revision, frozen cases and a migration for old rules.

## Names to settle first

1. `part_of` (`partOf`) silently returns zero for a zero denominator.
   Call that behaviour `part_or_zero`. Add a checked ratio that gives an
   `arithmetic` gap. Do not change existing verdicts silently.
2. `Band` can sound like a permitted interval. Call it `FailBetween` and
   name the lower end first. Both endpoints pass.
3. TypeScript `fails` takes shown places before the optional limit name.
   Replace the two trailing arguments with an options object in a future edit.
4. `near` stops the read at a survey edge. `near_if_covered` can return
   no list so a rule can give a bound. Call the latter `try_near` and
   document that an uncovered search still leaves a gap without proof.
5. `Drawn` has two Python import paths. The park now uses
   `loxodrome.rules` throughout. The other path is private.
