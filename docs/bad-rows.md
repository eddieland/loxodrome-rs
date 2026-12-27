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

Check the header before applying an edit. Refuse broken JSON, a broken header or table,
or an unknown kind. A newer kind could change which rules cover a whole table.
A misspelled field has a smaller boundary. Reject the row and honour declared aliases.
Without a unit reject each supplied quantity. A blank or null needs no conversion.

Give each rejected occurrence one [schema finding](results.md#schema-problems).
Use the first trusted place as its pin. Reject all claimants to a repeated id.

An absent or wrong-kind target rejects the source. If a rejected target has a permitted
kind, the source stays available for independent checks and the link stays unresolved.

## What could have been read

A malformed plan or unusable identity excludes the row. A broken height
or required whole number withholds that read. The other measurements can run.

Keep usable outlines and links separate from live values. Record a gap for every rejected
subject and known pair. Check actual reads, including counts and exception lookups.
A supplied table, even an empty one, covers only its own kind. Name an absent table in `missing_table` on searches, incoming counts and links to absent targets. Rule examples draw a complete population.
An unreadable destination can affect every reverse list for that property. Other
link properties on the same row retain the destinations they name. Test the
requested kinds and distance, even for empty searches. Without a usable location
every search for that kind is uncertain. Bind the evidence to each piece's manifest.

`make test-native` runs [the table](../tests/bad-rows.mjs) and [120 paired parks](../tests/bad-row-pairs.mjs).
See [opening times and report bytes](../bench/bad-rows.md).
