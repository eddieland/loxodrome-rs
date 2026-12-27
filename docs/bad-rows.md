# Judge what the park can tell us

Measure `4a21294` with `tests/park/single.json`. Add a second pair T/Q, chute C and pit B.
Change one thing at a time. Both S/P and the control T/Q normally break `post.near`.
The command, Python's `example.judge` and the page in Node and Chromium agree on the outcomes.

| Change | Before, problem or refusal | After, problem and expectation | S/P after |
| --- | --- | --- | --- |
| None | J0 — | J4 — | Finding |
| S.age_group = big | J0 S, unknown choice, both findings | J4 S.age_group, toddlers or all | Gap |
| S.posts = [B] | J0 S, B is a pit | J4 S.posts, post required | Gap S/B |
| S.posts = [Z] | J0 —, dangling link warning | J4 S.posts, existing post required | Gap S/Z |
| P latitude 91000000000 | J0 P, latitude outside range, link warning | J4 P.at, ±90000000000 | Gap |
| C.is_wet = "yes" | R expected true or false | J4 C.is_wet, boolean | Finding |
| B.depth = "deep" | R expected Length | J4 B.depth, Length number | Finding |
| S.age_grop = all | R unknown property | J4 S.age_grop, known field names | Gap |
| Table slyde | R unknown kind | F unknown kind | None |
| pit.depth unit = steps | R unknown Length unit | J4 B.depth alone unavailable | Finding |
| Omit pit.depth unit | R missing unit | J4 B.depth, unit for Length | Finding |
| Append another post P | R P appears twice | J4 post P.id twice, unique id | Gap |
| One height for two C positions | R expected matching arrays | J4 C.heights_mm, two heights | Finding |
| Replace P with 7 | R expected list of objects | J4 post row 1, object required and S.posts, post required | Gap |
| Truncate to `{` | R unexpected end of JSON | F unexpected end of JSON | None |
| Repeat module | J1 —, set aside | J1 —, set aside | Finding |

**J** means judged, JSON report on stdout, exit code as shown. T/Q survives every J.
A dash means empty `problems`. Before, entries held `id` and `text`. Wrong, missing and out-of-range
targets already gave a gap for the pair.
Stderr is empty except for the indicated link warnings and set-aside diagnostic.
**R** means refused, no stdout or report, one plain error on stderr, exit 1.
**F** gives JSON on stdout with one `fatal: true` problem and `text`, no verdicts,
empty stderr and exit 3. Libraries have no streams or exit code. Previously the page
threw and Python raised `SchemaError` on R, or `JSONDecodeError` before the call on
truncated input. Now both take raw JSON. The command, page and Python judge set aside a repeated rule with the same message.

## Where to stop

Check the header before applying an edit. Refuse broken JSON, a broken header or table,
or an unknown kind. A newer kind could change which rules cover a whole table.
A misspelled field has a smaller boundary. Reject the row and honour declared aliases.
Without a unit reject each supplied quantity. A declared but unknown unit leaves only that field unreadable (`invalid_unit`). A blank or null needs no conversion.

Give each rejected occurrence one problem with `kind`, `id`, one-based `row`, `property`,
`found`, `expected`, `text`, a fixed [code and result key](results.md#schema-problems) and
the first trusted place in `at`. Use null for an unreadable id or unavailable place. Reject **all** claimants to a repeated id across kinds. Order cannot establish identity.
An absent or wrong-kind target rejects the source. If a rejected target has a permitted
kind, the source stays available for independent checks and the link stays unresolved.

## What could have been read

A bad cell currently invalidates the row. Keeping its siblings would require tracking
invalid cells through reads, settings, replay and piece manifests.
Keep usable outlines and links separate from live values. Record a gap for every rejected
subject and known pair. Check actual reads, including counts and exception lookups.
A supplied table, even an empty one, covers only its own kind. Name an absent table in `missing_table` on searches, incoming counts and links to absent targets. Rule examples draw a complete population.
An unreadable destination can affect every reverse list for that property. Other
link properties on the same row retain the destinations they name. Test the
requested kinds and distance, even for empty searches. Without a usable location
every search for that kind is uncertain. Bind the evidence to each piece's manifest.

`make test-native` runs [the table](../tests/bad-rows.mjs) and [120 paired parks](../tests/bad-row-pairs.mjs).
See [opening times and report bytes](../bench/bad-rows.md).
