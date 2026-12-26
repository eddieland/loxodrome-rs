# Judge what the park can tell us

One change per run at `4a21294`. Start with `tests/park/single.json`, add a second pair T/Q,
a chute C and a pit B. Both pairs break `post.near`. T/Q is the control. Compare
`lox-judge`, Python's `example.judge` and the page's `judge` in Node with the same rule.

The table gives the shared outcome and the command's streams and status.
**J** means judged, JSON report on stdout, empty stderr. **R** means refused,
no report or stdout, one plain error line on stderr, status 1. Python raises
`SchemaError` and the page throws on R. **F** means a JSON report on stdout
with one `fatal: true` problem, empty verdict lists, empty stderr and status 3.
Python's JSON decoder raises `JSONDecodeError` before the call on truncated input.
Library calls have no process streams or status. A dash means an empty `problems`.
J0 and J4 give exit status after J. The last row tests the command and page only.

| One change | Before, including problem or refusal | After, including problem |
| --- | --- | --- |
| None | J0 — | J4 — |
| S.age_group = big | J0 S, choice, both findings | J4 S.age_group |
| S.posts = [B] | J0 S, wrong kind | J4 S.posts |
| S.posts = [Z] | J0 —, warning on stderr | J4 S.posts |
| P latitude 91000000000 | J0 P, latitude, warning on stderr | J4 P.at |
| C.is_wet = "yes" | R boolean | J4 C.is_wet |
| B.depth = "deep" | R Length | J4 B.depth |
| S.age_grop | R unknown property | J4 S.age_grop |
| Table slyde | R unknown kind | F unknown kind |
| Omit pit.depth unit | R missing unit | J4 B.depth |
| Append another post P | R P appears twice | J4 both post ids |
| One height for two C positions | R positions | J4 C.heights_mm |
| Replace P with 7 | R expected list | J4 post row 1 and S.posts |
| Truncate to `{` | R JSON | F JSON |
| Repeat rule module | J1 —, set aside on stderr | J1 —, same diagnostic |

Status 4 means findings. A stopped regular rule takes priority (1), then findings (4),
then a completed run without findings (0). Usage and setup errors take 2.

## Where to stop

Keep the typed JSON reader and column layout. Check the header before applying any edit.
Refuse invalid JSON, a broken table or header, or an unknown table name. A new kind
could change which rows a rule covers. A misspelled field has a smaller boundary.
Reject its row, honour declared aliases and never silently ignore the spelling.
An absent unit affects each supplied quantity in that column. Leave a blank or null alone.

Give each rejected occurrence one problem with `kind`, `id`, `property`, `found`, `expected`
and readable `text`. Use a row number when the id is unavailable. Compare ids across
all kinds before accepting any claimant. Reject every copy, even identical ones.
Order cannot establish identity. A reference to that id stays unresolved. Nothing
inherits the values of an earlier copy or of the row before an edit.

## What could have been read

Reject a source with a wrong-kind or absent destination. If its destination was
supplied but rejected, retain the source and withhold answers that depend on that link.
Keep the rejected kinds, ids, usable outlines and outgoing links apart from live rows.
Count each rejected subject as a gap. Check actual reads, including list lengths,
lookups for exceptions and searches that would otherwise return an empty list.
A known destination narrows a reverse dependency. An unreadable destination can
affect every reverse list for that property. Check the requested kinds and distance
against usable outlines. Without a location, every search for that kind is uncertain.
Carry the same evidence into checked pieces. A repeated delivery is still an error.

Compare seeded parks before and after breaking one row. Require a gap for every
lost finding, test affected passes too and keep independent findings. Compare
whole and cut maps, edits and repairs, report bytes and paired opening times.
