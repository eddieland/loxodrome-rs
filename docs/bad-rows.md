# Judge what the park can tell us

Use `tests/park/single.json` as a control. Slide S and post P break
`post.near`. The table describes changes to the same park.

| Change | Engine result | Pair S/P |
| --- | --- | --- |
| Set S.age_group to big | `schema.invalid_choice/S@age_group` | Gap pointing to the finding |
| Give post P a latitude of 91000000000 | `schema.geometry/P@geometry` | Gap pointing to the finding |
| Duplicate P | Two `schema.duplicate_id` findings, one for each claimant | Gap |
| Give a chute one invalid height | `schema.height` on the chute | Still judged |
| Omit crs, supply an unknown table or truncate the JSON | One fatal problem | No judgements |

Run `make test-native` to compare the three hosts. Schema findings count toward
exit 4. Refused maps have status 3 and empty verdict lists.

## Where to stop

Give each JSON name only once in its object. If two lists describe nets,
put both sets of rows in a single `net` array. A repeated table or field
refuses the whole map. Pass the original JSON text to `Map.of_rows` to
check names. A Python dictionary has already lost any earlier value.
A link list can still refer to the same target more than once.

Check the header before applying an edit. Refuse broken JSON, a broken header or table,
or an unknown kind. A newer kind could change which rules cover a whole table.
A misspelled field has a smaller boundary. Reject the row. Only current names are valid.
Without a unit reject each supplied quantity. A declared but unknown unit leaves only that field unreadable. The `schema.invalid_unit` finding carries the supplied unit and the gap points to it. A blank or null needs no conversion.

Give each rejected occurrence one [schema finding](results.md#schema-problems).
Use the first trusted place as its pin. Reject all claimants to a repeated id.

An unnamed row keeps its own finding across edits, even when the next
submission uses the same row number. A new, unique id clears one occurrence
of the same kind with the same usable drawing and all other fields unchanged.
The comparison includes the original heights. For a park chute, `null` means
the surveyor left a sample unmeasured. A string there breaks the height
promise. Giving the chute an id preserves that distinction. A scalar or a row
without a usable outline needs a fresh snapshot or replacement of its table.

A wrong-kind target rejects the source. For an id with no row, check every
possible destination table. If any is absent, following the link gives
`missing_table` about that table. If all are supplied but one has
[a survey window](coverage.md), the gap is `outside_coverage`. Neither gap
has a `cause` or a schema finding. A claim of `"world"` cannot supply a table.

With every destination supplied and global, even as `[]`, an absent id gives one
`schema.missing_target` finding per affected source property. Following that
link gives a gap with this finding as its `cause`. If a target of a permitted
kind was itself rejected, its own finding explains the gap. In each case
the source stays available, `written` counts all entries and `each` keeps
every pair key. In an edit, `"post": null` withdraws the table and its rows.
Omitting it leaves it unchanged. Removing its last row leaves it supplied.

## What could have been read

If a required drawing is missing or unusable, `schema.geometry` names the
thing to fix and every applicable rule gives it a linked gap, even a rule
that reads only a number. An unusable identity also excludes the row.
A broken height or required whole number withholds that read. The other
measurements can run.

Keep usable outlines and links separate from live values. Record a gap for every rejected
subject and known pair. Check actual reads, including counts and exception lookups.
A supplied table, even an empty one, covers only its own kind. Name an absent table in `missing_table` on searches and incoming counts. Rule examples draw a complete population.
An unreadable destination can affect every reverse list for that property. Other
link properties on the same row retain the destinations they name. Test the
requested kinds and distance, even for empty searches. Without a usable location
every search for that kind is uncertain. A known outline sets the first uncertain
position in distance and id order. A rule can stop before it. Counting or going
past it cancels the verdict and pending emissions. Bind the evidence to each piece's manifest.

`make test-native` runs [the table](../tests/bad-rows.mjs) and [120 paired parks](../tests/bad-row-pairs.mjs).
It also runs 48 [coverage comparisons](../tests/coverage-pairs.mjs). Repeat the longer
run with `PARK_CASES=2000 node tests/coverage-pairs.mjs` after building the same modules.
See [layout 2 costs on 100,000 park rails](../bench/lines/README.md) and the
[earlier row recovery comparison](../bench/bad-rows.md).

## Checking for false passes

To reproduce the missing-list defect on `1288373`, use the seven rules in
`bad-row-pairs.mjs` on `draw(i, 2 + i % 3)`, seeds 1 through 250. Remove the net
table on odd seeds and the slide table on even ones. Count a surviving job that
went from findings or a gap to a pass. This reconstruction found **385** such jobs
in 210 parks before the fix and **zero** at `6a33e1e`.

The longer run uses ten rules and 16 changes. Compare the whole report with
the joined report on both sides of each change. Then match jobs by rule and
first id. Only an owner removed with its table can disappear. Every remaining
answer must either agree with the original, including its measurements, or
give a reason for no verdict. Check the expected gaps directly as well, including
forward links, `each`, reverse lists, inherited limits, custom measurements,
searches around places and shapes, and emissions. Check that a nearer known
frame wins when a later one is rejected, including ties resolved by id.

On 2,000 pairs, layout 2 at `9fee251` reproduced the counts from `8b1e3c2`.
90,994 jobs survived. Before damage 34,831 of these jobs had
findings and 3,920 had no verdict. None became a pass. All 250 checks of an
unaffected nearest answer kept it. All 4,000 whole reports matched the joined reports.

For incremental changes, run `PARK_EDITS=1000 uv run pytest -q tests/test_bad_rows.py -k anonymous`.
The 1,000 invented parks take 12 edits each. Add unnamed slides and nets, sometimes
several at once, or restore one id. After every edit compare the live findings,
the jobs without a verdict and the number of distinct schema findings with a fresh
snapshot of all outstanding occurrences. All 12,000 comparisons matched. The [short run](../tests/test_bad_rows.py)
uses 16 parks. [The piece tests](../tests/pieces.mjs) check that the 498 mm
clearance finding survives a rejection of the distant support in all three languages.
