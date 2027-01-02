# What a rule is, for the engine

A rule can come from any language. The engine sees only what is on this page: data that the rule says about itself, and, if it is compiled, a WebAssembly module with that data in it. [`page/rules.mjs`](page/rules.mjs) is a host for modules in a page, [`host/`](host/src/lib.rs) one outside of it, and [`loxodrome/src/loxodrome/rules/run.py`](loxodrome/src/loxodrome/rules/run.py) one for functions in Python.

For [promises to rule authors](docs/rule-stability.md), keep the source,
examples, schema and settings. Rebuild compiled modules against this contract.

## What it says about itself

JSON, in the custom section `rule` of a module. Quantities are written with their unit. **The engine refuses a name that is not on this page**, at every place: passed over, it could lose a finding. So a new name needs no new `format`, since an engine from before it refuses it, but a name that now means something else does.

```json
{
  "format": 4,
  "words_of_core": 3,
  "schema": "81c1a52f5a0be8ad",
  "words": { "words.py": "9d2f0a7b1c3e4f50" }, "measures": { "sag": "5b1e0c9d7a3f2468" },
  "properties": [["swing", "seats"]], "kinds": ["swing"], "texts": ["wood"], "labels": ["near"], "files": ["rules/swing_room.py"],
  "rule": {
    "id": "swing.room", "version": 1, "text": "Seats hang far enough apart.",
    "kind": "swing", "link": null, "numbers": [],
    "limit": { "name": "min_room_mm", "value": { "count": 1200, "unit": "mm", "of": "Length" }, "stricter": -1, "why": "Where it comes from" },
    "exceptions": [{ "where": { "age_group": "toddlers" }, "limit": { "count": 900, "unit": "mm", "of": "Length" }, "off": null, "severity": "warning" }],
    "severity": "error", "range": [500, 3000], "trial": false, "when": "instant",
    "reach": { "count": 5, "unit": "m", "of": "Length" }
  },
  "examples": [{
    "name": "Too close",
    "things": [{ "kind": "swing", "id": "A", "values": { "geometry": [[0, 0], [2, 0]], "seats": 2, "age_group": "all" } }],
    "expect": [{ "on": "A", "value": { "count": 1, "unit": "m", "of": "Length" }, "at": [0, 0], "shown": {} }]
  }]
}
```

The [`lox find` report](docs/find.md) keeps rule hits separate from the
`measurements` catalogue in JSON format 1. Measurement search leaves
rule filters, scores and evidence unchanged. A declaration alone gives
no evidence of a compiled call.

For `lox find`, the shared compiler may also write a separate custom section `lox.reports`. Its JSON list gives pairs such as `["emit","slide"]` and `["name","frame"]` for the types of additional subjects. A host ignores this advice. The section changes the module digest when present.

The optional `lox.calls` section lists the library calls resolved by
the compiler as JSON strings such as `"near"`, `"Line.places"` and `"kinds.turns"`.
It supplies examples for `lox find`. Like `lox.reports`, it changes the
module digest and has no effect on execution.

- **`schema` and `words`** are [digests](#what-a-digest-is), as `lox-schema layout` prints them: of the schema, and of each file with words that is built into the module. `words_of_core` goes up when a word of the engine changes its meaning. If one of the three is not what it is now, the engine refuses the rule: build it again.
- **`measures`**: which edition it was built with of each [measurement](#measurements-in-a-module-of-their-own) that it calls. Another one is refused too.
- **`properties`, `kinds`, `texts`, `labels` and `files`** are what the numbers in a module stand for. A rule that is no module leaves them out.
- **`link`**: a property of `kind` that is a link, and not one that turns another around. Then each of its links is judged, with both ends.
- **`limit`**: its name ends in the unit in which the engine counts, in small letters and with `_per_` for a slash: `max_load_kg_per_m`. `stricter` is 1 if a smaller limit is stricter, and -1 if a larger one is. A limit can be a whole number, without a unit.
- **`exceptions`**: another limit or severity for some values of the `limits_by` of the schema, or `"off": true`. The innermost place that is named holds. For a link each end is held against its own limit, and of two that are broken the one with the higher severity is told. One by a property that nothing of what is judged has is refused.
- **`severity`** is `info`, `warning` (also if it is left out) or `error`. **`range`** is what others may set the limit to, in its unit; without it they may not. **`trial`** and **`when`** are said to the host, in the facts. The engine does nothing with them: a host puts what a rule on trial says apart, and a page runs each rule at its time. [How they get here](#the-file-beside-a-rule-and-a-profile).
- **`reach`**: how far from what is judged it finds what is near, up to 20 km. A rule that does not look leaves it out. `near_place` and `near_thing` give -1 if it asks for more, or from a line that a measurement made, and then `judge_said` is an error, whatever the module made of that. So ask it before another rule judges. It counts from the first end of a link. A search from a linked area must cover its whole footprint, including the border and the even-odd interior. A rule that looks from a thing that a link leads to has less left, and beyond that gets -1 with the reason `beyond_reach`: that can be the fault of the map. So whoever judges only a part of a map brings `reach` and a millimeter around each thing that is judged, or the rule finds nothing there and nobody hears of it. **If what is judged has no place, such as a list, nobody can hold the rule to that**: it looks from each thing that a link leads to, so bring `reach` around all of those. `rule_facts` has it as `reach_um`, and whether what is judged has a place as `has_place`.
- **`examples`**: positions in meters east and north. What `values` leaves out is not known, and surveyed vertices carry their height as the third coordinate. `expect` has findings, and `{"on": "A", "reason": "missing_value"}` for no verdict. `on` is the escaped key after the rule and its first slash, such as `A/B` for a link or `A@B` for an emission. An empty `expect` requires no findings or gaps. A skipped comparison also satisfies it. To verify a pass, judge the map with pass recording and check the key. At least one example has to have a finding. The engine draws each at four places on Earth, and turns it at three of them. With `"north_up": true` it does not turn it, for a rule that compares with north.

### Decisions

A format 4 rule declares a decision by omitting `limit` from `rule`.
Its numbers can only be inputs. Severity, trial, reach, selectors and off
still apply. A failure needs at least one end certainly enabled. A switch
that can change the outcome gives a gap. Use the highest possible severity.
Passes use the usual optional keys. A failure has `reason` in place of
`measured`, `unit` and `limit`. Expect it with
`{"on":"C","reason":"survey missing","at":[0,0]}`. The presence of `at`
distinguishes a finding from a gap, including when the pin is null.

Return 3 for a pass or 4 for a failure. At byte 32 write an i32 index
into the rule's own `texts` (−1 for a pass), independent of map text
numbers. Reasons must contain visible text, fit in 512 UTF-8 bytes
and contain no control characters or line breaks. Whitespace and invisible
characters alone are empty, but may stand beside visible text. These are
the exact code points, in hexadecimal. The list is frozen for format 4.

```text
control characters and line breaks
  0000-001F 007F-009F 2028-2029
whitespace
  0020 00A0 1680 2000-200A 202F 205F 3000
invisible
  00AD 034F 0600-0605 061C 06DD 070F 0890-0891 08E2 115F-1160 17B4-17B5
  180B-180F 200B-200F 202A-202E 2060-206F 2800 3164 FE00-FE0F FEFF FFA0
  FFF0-FFFB 110BD 110CD 13430-1343F 1BCA0-1BCA3 1D173-1D17A E0000-E0FFF
```

Every string in format 4 `texts` must meet these requirements, including
unused entries. A map literal that cannot be a reason has the single key
`literal`, as in
`["survey missing", {"literal":""}]`. The second slot supplies an empty
string for map comparisons. Selecting it for a failure or skip stops the
rule. Format 3 still uses plain strings throughout.
Use bytes 24 and 28 as for a reading, with
−1 and 0 for a pass. Call `judge_decided(rule, code, reason, place)`.
For an emission use `emit_decided(other, code, reason, place)` with four
i32 arguments and the same result and station rules as `emit`.
An unanswered read still takes precedence.

### Findings without a map pin

Use the ordinary default place for a permit. If **every concrete kind in
the key** declares no geometry, the default gives `"at": null, "no_place": true`.
Check the first subject, the other end of a judged link and any emitted target.
Extra names and shown places do not change the key. An explicit pin still
wins and must resolve. Never substitute a named subject's position.

If any of those kinds declares geometry, including optional or inherited
geometry, the default still needs the first position of the first subject.
For a permit linked to a post, give a pin explicitly. The engine cannot
choose a point on the post for the author. A missing or unusable drawing
does not change the kind. For a [missing optional drawing](#optional-drawings)
on the first subject, a new rule gives a gap naming the drawing. Keep
named witnesses in `shown` on that gap as on an unpinned finding. A witness
never supplies the default pin. Keep read failures, schema gaps and invalid
pins as before. Save the distinction when rechecking a passing measurement.
A null `at` without `no_place`, as on some schema findings, means the
position is unavailable. Readers must not infer the kind from that null.

In an example, `{"on":"P","value":1,"at":null}` requires a finding without
a pin. A coordinate pair still requires a real pin. Keep `at` present on
findings, omit it on gaps and check named places separately. Format 3
and core revision 3 stand. No new word or handle is needed. Earlier hosts
reject the null example when reading the rule. Without such an example
they can load the module but stop the rule on its first unplaced failure.

### Package and engine versions

Stable releases of the Python package, the npm package and all crates share
a version. The engine gives it as its own, in a [kept run](#kept-runs) too.
The layout format and core revision below are independent of that number.

Rebuild all rule sources for 0.2.0 with format 4. A compiler given an
older declaration may retain format 3 only for rules that 0.1.1 can load.
Decisions, explicit skips, rounding steps, pair searches and the
[newer units](#units-in-python-rules) require format 4.
A numeric rule has a primary limit. A decision omits that field. Omit
`limit`, `range` and `horizon` when absent. Format 4 refuses null for
any of these fields. The layout and measurement modules stay at format 3
and core words at revision 3.
A 0.1.x host rejects format 4 at the header. Upgrade the host before
loading a new rule. Format 3 rules retain their original numeric meaning,
including on replay. A rebuild changes the module digest. Keep the original
bytes to reproduce the build. No version selector or key suffix is required.

Future schema ranges belong in the layout's property declarations and its
digest. A changed layout needs matching rebuilt rules and measurements.
Rules already carry the digest, so ranges need no field in a rule or change
to its calling convention. The native and JavaScript hosts refuse unknown fields on a layout property, including `range`, until they can enforce them.

Keep the layout and measurements with their rule. The author versions of the
schema and rule are independent. New builds on a schema with optional
drawings set `requires_optional_drawings: true` in the `rule` or `measures`
section. A 0.1.0 host refuses this unknown field. Use each module's own
setting, including inside a measurement called from a newer rule.

Use current schema names in rows and profiles. The alternative selector `any` is reserved, including as a primary limit name.

The compilers write `reads` from the final core imports, including helpers and
branches. Hosts compare the sorted names to the module. No declaration grants
a read. On every import, check `read_status` before returning to guest code.
One interrupts this call and discards its staged answer. Two stops the rule.
A zero permits the result, including the missing-sample marker for an optional
height. A forward link whose destination could be outside the survey
also returns control so a walk can try another branch and give a
bound. The [optional searches](#map-coverage) likewise return control at a survey edge.
The pending gap prevents an ordinary answer,
including an empty return. During an open emission the engine retains an unanswered read for
that emission and returns zero to the host. Closing the emission converts
the first such failure to a keyed gap, even if the module ignored the
sentinel. An invalid operation still stops the rule. A nested Python judgement has its own reads, failures and pending
answer. Returning to the caller restores its first failure even if it caught
the exception. Compiled rules cannot import the host's judgement controls.
A new call, map selection or edit retires all tickets. `geometry_of`
binds a ticket to the owner, property and declared type. `geometry_vertex`
issues original vertices, `vertex_height` reads observations and
`geometry_height` interpolates only on that same owner. A judgement cannot
report a result after an edit or a switch to another map while the rule was
running. The [park guide](docs/geometry.md) gives row and schema syntax.

### Optional drawings

A row with an optional drawing stays live. `drawing_state(thing, property)`
takes and returns i32. Pass the global property number or −1 for the owner's
drawing. It returns 1 for drawn, 0 for explicit null and −1 for unknown,
without a gap. A foreign property invalidates the call. The probe ignores
heights. `knows` tests for a nonnegative result and `is_drawn` tests for 1.
`geometry_of` returns −1 for either absence. Only omission blocks this read.
A plan operation on the owner, including vertex counts and searches
from it, blocks on either absence. The gap is `missing_value` about the
property name on the first judged thing or the id of another row.
Only a finding needs a pin. A measurement independent of the drawing
can pass. If it fails and the automatic pin needs an absent optional
drawing, give the same gap unless the rule supplies another place.

Unmarked revision 3 modules retain their original reads. Both kinds of
absence give −1 from `geometry_of` without blocking. Owner operations
keep their original empty-input behaviour. If the first subject lacks
its optional drawing, a finding without an explicit pin still stops an
unmarked rule. The following search correction applies
to both marked and unmarked modules.

After reach, table and window checks, a nonnegative search returns
the drawn matches. An omitted or null drawing of a requested kind
marks the result incomplete. Both search variants retain breaches.
An otherwise passing comparison or a return without measurements gives
a `missing_value` gap about one unlocated id. Use the first affected
table in schema order, then its smallest id in byte order. A search
inside an emission affects only that target. Passing emissions from a
shared incomplete search give one gap on the judgement. Checked pieces
carry one witness per table and edits to a witness can matter anywhere.
Links and reverse counts still include live unlocated things.
`near_place_drawn` and `near_thing_drawn` have the same signatures
as `near_place` and `near_thing`. They search only drawn rows, so
unlocated neighbours cannot prevent a pass. They still require a located
centre and apply all checks on coverage, tables and rejected rows.

For all three searches a centre from an absent optional drawing gives
`missing_value`, including in an unmarked module. Charge the gap to the
emission that uses the place, even when the rule called `place_on`
before opening that emission. Other targets keep their answers. In a
marked module an unused request for such a place still leaves a gap.
A place ticket from a previous judgement is an error.

### The file beside a rule, and a profile

Python authors give settings in [the decorator](docs/tree-example.md) or in
[a file beside the rule](docs/settings-decorator.md). Supplying both is an error.
Rust and TypeScript use the file. The Python loader translates literal settings
to the same TOML. **Only the engine judges settings** and applies profiles.

```toml
severity = "error"
min_room_mm = 1200                  # under the name of the limit, a whole number in its unit
why = "Where it comes from"
range = [500, 3000]                 # may be left out, as all below
trial = false
when = "instant"                    # or "debounced", "on demand", "batch"
except = [{ where = { age_group = "toddlers" }, min_room_mm = 900, severity = "warning", why = "They swing low" }]
```

- **`fill` puts that into what a rule says about itself**: `lox-schema finish SCHEMA.toml SAID.json RULE.toml IN.wasm OUT.wasm`, or `fill_settings(layout, said, file)` for a rule that is no module. What a library says before that has `"limit": { "name": "min_room_mm", "of": "Length", "stricter": -1 }` and none of the rest. So a module is a whole rule, and needs no other file.
- **`open_rule` takes the same file once more**, if it is newer than the module, and a profile. Its examples are judged with what the module was built with.
- **A profile is one file for many rules**: a table for each id, `["swing.room"]`, with the same names but `range` and `when`, and with `version`. `why` is asked for, and `version` if it sets a number. A mismatched version is refused. It is refused if a number is out of the range; if a number or a severity of it would loosen an exception of the rule that it does not name; and if one of its exceptions does nothing, because the rule is off there and it does not say `off = false`. `off = true` for a place means all of that place, also where the rule has other limits, but not where the rule itself says `off = false`; `rule_notes` has that.
- **`rule_notes`** says after a map is judged what whoever wrote the profile should know: which of the rule's exceptions are looser than what it sets, and in which of its places nothing lay on that map, or the rule was off. Ask while the map is still open. `strangers` says which rules it names that are not there. For [checked pieces](#checked-pieces), merge the observations behind the notes. A piece with no matching thing cannot say whether the rule was off everywhere else.

### Flags and additional numbers

Each `except` has one nonempty `where` table (all entries) or one nonempty
`any` list of such tables (any alternative). The reader expands alternatives
in order. Use a TOML boolean for a flag, a string for a text or a single
link id. For an optional choice or single link only, boolean `false`
matches explicit null. The string `"false"` is still text. The section
carries the same types in `where`. A finding reports a matched absence
as JSON null. An omitted selector admits every possible answer, including
none where permitted. A known link with an unknown parent cannot be none. The field
`limit.where` in a finding spells flag values as strings. A required flag
can be true or false even when missing. An optional one can also be empty.
Only possible matches enter the comparison. See [three files](docs/limits.md).

`rule.numbers` lists additional numbers in declaration order. Use an empty
list for a single limit. Each entry declares `name`, `of` (quantity or null for a count) and
`stricter` (1 for a maximum, -1 for a minimum, 0 for an input). A name must
be distinct from every other number and from the settings keys. The file's
`[numbers]` table gives each name a table with whole `value`, nonempty
`why` and optional inclusive `range`, in its named unit. The filled section
has these fields on each entry. In a profile the names go directly beside
`version` and `why`. A profile needs a version even for a choice made only
in an exception. Every choice must have its own
permitted range. Exceptions may change any limits by name. In the section
additional overrides are a `numbers` object of names to whole values.
Inputs hold throughout the rule.

A primary or additional limit can declare a boolean `exact`. True compares
the returned `f64` in base units against the whole setting times the unit
factor. False rounds the reading to the named unit, ties away from zero.
The rule file can give `[comparison]` with a limit name and `"exact"` or
`"rounded"`. The section keeps these choices in `rule.comparison`.
When the primary count is itself called `comparison`, the file key
holds that count instead. Set comparisons on other limits in code.
Refuse conflicting declarations, unknown names, inputs and separate
choices on upper ends. An unmarked quantity rounds to the named unit.
Format 4 can give a rounded quantity limit an explicit `round_to`,
for example `{"count":5,"unit":"mm","ties":"away_from_zero"}` for 5 mm or
`{"count":1,"denominator":2,"unit":"mm","ties":"away_from_zero"}` for 0.5 mm.
The step is `count / denominator` in the limit's named unit. The denominator
defaults to 1. Both parts must be positive integers below 2^53, in lowest
terms. Refuse settings that need 2^53 or more steps from zero. Multiply
the raw reading by the denominator and divide by the unit factor times
the numerator. Round once to the nearest integer with halves away from
zero, then multiply by the numerator and divide by the denominator.
Omitting `round_to` keeps the one-unit step. Format 3 has no such field. Reject other tie policies and steps on
counts, inputs, exact comparisons or upper ends. Defaults, range endpoints,
exceptions and profile values must be multiples of the step, including
both ends of a band. In edge examples for a rounded reading, one unit
below or above means one rounding step.

A table with only rounded choices may be omitted after validation.
When applying a file to a compiled module, keep the stored choice for
each limit the file leaves unmarked. Do the same on replay.
Counts stay whole either way. A profile or exception changes values
only. A new rule file can change a choice left open in code. Compare
saved readings again.

For exact quantities an expected finding may give a fractional value.
Optional `tolerance` is a positive quantity of that type. Compare the
original reading with the inclusive interval from expectation minus
tolerance to expectation plus tolerance, all in base units. This check
never changes the verdict.
For the edge tests below, an exact quantity needs a pass and a finding
each within one named unit of the edge. The verdict must hold in every
drawing. There is no need to hit equality with a drawn distance.

On a single limit, `break_at: true` makes equality fail. It is false
by default. A finding includes `limit.break_at` when true. Examples then
show a failure at the default and a pass one unit on the allowed side.

A primary or additional limit with `stricter = 1` may name an `upper` end.
The filled section lists these in `rule.ends` in declaration order as
additional numbers with `stricter = -1`, the same quantity and unit and
no reading slots. Both ends use the same measurement and comparison. Fail only
when it exceeds the lower end and falls below the upper end in the same
selector assignment. For exact quantities the lower value must be strictly
below the upper value. Counts and rounded quantities must leave at least
one representable reading inside. Check both defaults and overrides. For rounded
quantities and counts examples must pass at each default end and fail
one unit inside each. Name the band by its lower end. A finding adds
`limit.upper` with its own `name`, `value` and `where` from the same
assignment as `limit.value`. For several failing pairs prefer the largest
lower end, then the first pair in selector order.

The layout's `shared` object maps names to whole `value`, required `why`,
optional quantity `of` and optional `range`. It contributes to the schema
digest. A limit or band end may name one shared number in place of its
local settings. The filled entry records the name in `shared` and the
resolved default, reason and range. Require the same quantity and unit.
Inputs and shared definitions take literals only. A profile's reserved
`[shared]` table requires the schema version and a reason. Validate all
its names and whole values, apply them before rule-specific choices,
then check the resulting bands. No reading depends on a shared value.

Slots count from zero in declaration order in `numbers`, excluding the
primary limit. `rule_input(i32) -> f64` reads an input in base units.
`rule_also(i32, f64) -> i32` gives an additional reading in base units,
returning zero on success. Bad slots, wrong roles, duplicate readings and
missing readings on a measured result are errors. Return the primary measurement directly.
Compare all readings under each possible assignment of selectors. A setting
with the rule off passes. All passes mean a pass. Mixed verdicts give a gap
on the first selector in schema order that can flip the verdict with the other
selectors fixed. All failures give one finding, even if the breach varies.

`rule.horizon` is an optional positive count or quantity of the primary
reading, in the same encoding as `rule.limit.value`. Reject a greater
default, either range endpoint, exception or profile override, including
a newer file. For a primary band check both named ends, including the
ranges and values resolved from shared numbers. Additional measurements
have their own units and remain independent of this horizon.
For a search distance declare a length horizon and `reach`.
Reject a length horizon beyond the declared reach. Reach alone bounds
searches, since the rule may measure something else entirely.

`rule_bound(direction, reason, subject) -> i32` takes three i32 arguments
and returns zero on success. It attaches one inclusive bound to the next
primary reading, returned or emitted. Use 1 for a lower bound, −1 for an
upper bound, a gap reason code and the thing whose contribution is
uncertain. Code 10 (`horizon`) requires a declared horizon. Codes 5 and
6 cannot describe bounds. Compare over all completions of the
endpoint with its chosen comparison, with the same selectors for every reading. Failure for every
completion gives a finding. A pass for all gives a pass. When the unknown
remainder can change the outcome, give the supplied reason and the id of
`subject` as `about`. A reported bounded reading adds `bound` with the
string `lower` or `upper`. Keep the bound and its explanation for replay.

A walk can meet a written id beyond a [survey window](#map-coverage).
The link read gives −1. The engine remembers the first uncovered table
in the current call or emission. Only an explicit `rule_bound` can
use that evidence for a comparison. If the bound leaves the result
open, the gap uses `outside_coverage` and that table in `about`. The
author must justify the bound over every unfinished branch. An
uncovered spatial search provides no candidates to count.

For `break_at`, an endpoint at the limit fails. A lower bound there
proves failure of `Below`, and an upper bound proves failure of `Above`.
For a band `(low, high)`, a lower bound less than `high` or an upper
bound greater than `low` allows both a pass and a failure. Every other
one-sided bound proves a pass for that band. Apply this test separately
to each enabled pair of ends, keeping all readings on the same selector
assignment. A certain breach of another limit still settles that choice.

Prefer an individually certain breach, then the failing end with higher
severity, then declaration order, primary first. `limit.certain` describes
the named limit. `limit.alternatives` lists all other possible breaches
in declaration order. Report the named reading, unit and loosest threshold
it broke at that end. Use the highest severity of any possible failure at
either end. See [the worked example](docs/numbers.md#when-the-flag-is-missing).

An expected failure may name its `limit`. For ordinary limits on rules with additional numbers, examples
must demonstrate a pass at each default limit and a finding for that limit
one unit beyond.

`rule_facts.rerun` lists the input names. On a whole map a host may call
`judge_remember(rule, 1)`. For an empty return call `judge_emitted(rule)`
first. Call `judge_nothing(rule)` only when that gave zero. The engine retains
each target and station, local gaps and causes, all readings (even passes), names and coordinates. Supply every
`rule_also` before its `emit`. The next emission needs fresh readings.
An omitted or nonfinite reading, or a fractional count, invalidates the
emission even if the rule later returns a gap. Each emission gets its own
comparison and at most one finding. A gap from
comparison is reconsidered from the saved readings. A gap returned by the
rule cancels the pending emissions and is itself retained with its names.
After opening the same module with different settings, call
`judge_reuse(previous, next)` before closing the old rule. This moves the
cache and returns 1 for unchanged inputs, 0 for a fresh start, -1 for bad
handles. Cached calls are handled in the engine when choosing what to judge.
It rechecks selectors and limits, and asks for any readings it lacks.
Map changes and input changes invalidate the readings. Examples and checked
reads bypass the cache. `judge_remember(rule, 0)` releases it.

### What a digest is

FNV-1a of 64 bits, as 16 digits `0` to `f`. It finds mistakes, and not somebody who wants to deceive.

- **Of a file with words**, `words.` with any ending beside the schema, and **of a module with measurements**: of its bytes.
- **Of a schema**: of its layout, written as JSON in one way. It includes `format` and `crs`. It leaves out `digest`, `words`, `measures` and `version`, in each kind `class` and `about`, in each property `about`, and everywhere a name whose value is `null`, `false` or empty. Names stand in the order of their bytes, and there are no spaces. A whole number has no point, and another one is the shortest that reads as the same `f64`; all are below 2^53. In a text only `"`, `\` and what comes before the space are escaped, as short as JSON can. An object in a list or with a name stays, as `{}`, if all in it is left out. So a rule needs no new build for another text or author version. A new layout format changes the digest.

The engine works it out for each schema that it opens, and refuses one with another `digest`. [`digest/`](digest/src/lib.rs) has an example with its text.

## JSON map input

[`lox json-schema FOLDER`](docs/json-schema.md) describes a snapshot and
its rows in JSON Schema 2020-12. A snapshot that loads with no schema
findings must validate, as must each row against its table in `$defs`.
The engine still checks id uniqueness, link targets, geometry extent and
scaled quantities. Hosts continue to open the numbered layout from `lox layout`.

## Whole numbers on input

`2000`, `2000.0` and `2e3` give the same whole number. This applies to
positions in nanodegrees (including coverage shells), surveyed heights in
their declared unit, whole properties, examples, Python decorator
settings and TOML settings and profiles, including ranges and exceptions.
A value must be finite and integral with magnitude **below 2^53**.
At 2^53 a double can no longer
distinguish every adjacent integer. Both signs of that boundary and
everything beyond it are refused, even when a particular number is
representable. Each field keeps its own narrower limits. Strings and
booleans cannot supply numbers. JSON decimals and floating columns
are checked as decoded doubles, with no tolerance or rounding. Digits
lost when converting a decimal to a double cannot be recovered.
TOML and Python decorator settings also check the original decimal
places in the token. An integer range endpoint written without a decimal
point or exponent retains the full signed 64-bit range.

Heights in a millimetre survey must be whole millimetres. For `2000.5`
choose a finer unit in the schema and convert the data, or round before
writing it. When checking, trying, compiling or fuzzing a rule from
source, a height drawn with a `Length` must convert back to the supplied
count in its original unit. This rejects `mm(2000.0000001)`. When reading
a compiled module, including one in a kept run, the engine retains the
0.1.0 conversion. It rounds the quantity to whole micrometres before
checking the survey unit.
The [table adapter](docs/tables.md) rounds measured coordinates in
degrees to the grid. Both strict import and recovery require heights
to convert exactly from the source unit to the survey unit.

JSON ids and links are text. A table can also supply integer ids and
links, including large integers, since it preserves their decimal digits.
A floating id could already have lost those digits. Packed positions
and heights stay signed 64-bit integers and packed numeric cells stay
doubles. Format tags, module declarations, handles and indices keep
their wire types so that existing readers agree on the layout.
Python and Rust measurements keep typed integer arguments to distinguish
counts from quantities. TypeScript uses safe integers for whole numeric
inputs. In Rust and TypeScript, the example helpers take a Length per
vertex. The engine checks the height in the survey unit after conversion.
JSON files that differ only in writing `2000.0` or `2000` have different
source digests because `map_digest` hashes the original bytes.

## Units in Python rules

A quantity still occupies one base-unit f64. For a quantity absent from
the layout, use the [default scales](digest/src/units.rs). Explicit
tables keep their meaning. A measurement using a default type
includes its units in the printed layout. A column can hold a length or a
quantity of the schema's own. Refuse a schema or a layout whose column holds
another default type, since a map rounds a column to whole base units. A rule using the type alone
needs no new layout entry. The module still records the named units it
uses. A rule with a unit, a kind of quantity or an operation that 0.1.1
does not know declares format 4, so that 0.1.1 refuses it at the header.
A host refuses a format 3 rule that names such a kind without a table in
the layout.

A base count must have magnitude strictly below 2⁵³. Check the scaled
count before wrapping a bearing and check the result of each quantity
operation, including each addition in a sum. Test `abs(value) < 2^53`
so that infinities and NaN fail too. In plain checks and rules using
new units or operations, use [fault 15](digest/src/module.rs) to stop the
call. A new operation such as dividing two lengths, even inside a helper,
requires checks throughout the rule. Rules using only 0.1.1 syntax and
operations keep their original Wasm instructions and checks. An unused
import leaves those checks alone. The Python judge uses the same choice. A non-finite
`in_order` key still gives an arithmetic gap on the first affected thing,
including when a helper computes the key. A finite key outside the quantity
range stops the rule under the new checks.

A constructor on a recorded or computed number never rounds. Multiply the
number and the unit factor as f64. Take the nearest whole base count
instead only if dividing it by the factor gives the very same number, so
that 1.001 m is 1,001,000 µm. `held` in [the scales](digest/src/units.rs)
says it for every host. A number written in the source, also as a named
constant, must have such a whole count. Otherwise refuse the build and
name the nearest number that has one. A constant worked out by arithmetic,
as in `deg(360 / 7)`, keeps its fraction like a recorded number. Calling a
base unit directly, as in `um(0.5)`, may write a fraction.

0.1.1 had `mm`, `meters`, `Length` and the quantities of a schema. In a rule
that returns `Measured`, and so in every TypeScript and Rust rule, these
round any count to whole base units, halfway away from zero, as they did.
The declaration's format says nothing about this, since an old source built
again gets format 4 too. A unit times a number (`5.04 * mm`) and every later
constructor follow the rule above in either style. A helper follows the rule
that calls it, in the module and in the Python judge. Python works out a
constant or a default once for all rules, so refuse one there whose count is
worked out and not whole, as in `mm(10 / 7)`, in a rule that returns `Result`.

Two built-in quantities of the same kind divide to give a plain f64.
For built-in slopes, speeds, areas and angles, both spellings of a unit
and the two-argument constructor accept only numeric literals, module
constants built from literals by arithmetic, or numeric columns read
directly. Check the argument at its use, before emitting a module.
Lengths and durations still take computed counts.
Schema quantities keep `part_of` for ratios. For a slope in mm/m,
multiply the signed fall in µm by 1000 before dividing by the horizontal
run in µm. For the fall in µm multiply the slope in mm/m by the run in
µm, then divide by 1000. For area in dm² multiply the lengths in µm then
divide by 10¹⁰, or multiply the polygon measurement in m² by 100.
For speed in mm/s divide µm by ms. Keep fractions in each operation.
Division by either signed zero leaves an arithmetic gap. The existing
`part_of` keeps its zero fallback.

A bearing is a direction in [0°, 360°), stored locally as whole
nanodegrees. Check the range after multiplying degrees by 10⁹ or an
angle in millidegrees by 10⁶. Wrap the original input into one turn
before scaling it, round to nearest with ties to even and reduce modulo
360,000,000,000 to a nonnegative remainder. To add a turn, reduce the
turn first, then reduce the sum. For `a.turn_to(b)`, subtract a from b.
Subtract one circle above 180,000,000,000 or add one circle at or below
−180,000,000,000. Divide by 10⁶ for the angle in millidegrees.
A reversal is always +180°.

## Map coverage

Without `covers`, supplied tables have their usual global scope. For a window the host can give this header alongside the tables.

```json
{
  "crs": "OGC:CRS84",
  "covers": {
    "shell": [[-200000,-200000],[200000,-200000],[200000,200000],[-200000,200000]],
    "kinds": {
      "net": {"shell": [[-200000,-200000],[100000,-200000],[100000,200000],[-200000,200000]]},
      "slide": "world"
    },
    "incoming_m": {"frame.posts": 3}
  },
  "post": [{"id":"P","geometry":[99000,0]}],
  "slide": [],
  "net": []
}
```

* `shell` is one simple, closed outline without holes. Give at least three corners in either order. The last joins the first automatically. An explicit closing copy is allowed. Use integer pairs in nanodegrees, longitude first, with the map's ranges and zero longitude at a pole. Each corner must be within **600 km** of the first by straight chord in space. Each edge follows the shorter arc cut from the WGS84 ellipsoid by the plane through the two corners and Earth's center (a central section). Ordinary drawings and search reach retain their 20 km limits. Repeated corners, crossings and backtracking are refused. The outline can cross the antimeridian or contain a pole.
* The host promises **all rows whose footprints intersect the closed region**, even a line with both ends outside or an area surrounding it. Supply full drawings and links. Extra rows outside are welcome. An engine cannot detect a silently dropped row within a claimed region. `kinds` replaces the common outline for individual concrete table names. `"world"` promises the whole table. Neither a shell nor `"world"` supplies a missing table. A search of an absent table gives `missing_table`. An explicit `[]` answers within its scope.
* After checking the rule's reach and table presence, test every requested kind at the **actual search**. Use the same local plane and footprint as the distance test. A place needs the closed disk of the requested radius. A thing needs that radius around its entire footprint, including segments, the closing edge and the interior of an area. This applies after following links too. One point inside and sufficient clearance from every edge prove containment, even at a dent. A zero-radius point on the boundary is covered. A line or area touching it at zero radius conservatively gets a gap.
* Membership and outline validation use central projection onto a plane perpendicular to the first corner's surface normal, 6,378,137 m from the geocenter. The projected arcs are straight. Snap to the micrometer grid along east and north. For clearance, project nearby arcs into the actual search plane. Bound the deviation from each chord and bisect ambiguous arcs until that bound is at most 1 mm. Reserve two additional micrometers for rounding. Unresolved contact gives `outside_coverage`. With less than half a micrometer of bow use the snapped segment directly, including tangency for a positive radius.
* A search outside that guarantee has no usable prefix. Even if some candidates are known, ordinary `near_place` and `near_thing` give **no verdict** with `reason: "outside_coverage"` and `about` the first uncovered table. Inside an `emit_begin` callback only that emission gets the gap. Outside a callback the gap discards all pending emissions from that judgement. The words return −1 as for a missing table. A rule that skips the search pays no such cost. The search may be smaller than its declared `reach`.
* `near_place_if_covered` and `near_thing_if_covered` take the same arguments and use the same checks. At a survey edge they return −2, with a pending `outside_coverage` gap about the first uncovered table. An empty list rules out drawn matches within the window. An [undrawn neighbour](#optional-drawings) can still prevent a pass. Missing tables, rejected rows, reach errors and call budgets keep their usual behavior.
* After −2, `search_bound() -> i32` marks the next primary reading in this call or callback as a lower bound from completed searches. It returns zero on success. It requires an unfinished search and excludes other bounds. The engine compares [all completions](docs/numbers.md#bounds-and-horizons) and keeps the gap when the reading is inconclusive. An empty return, an ordinary reading or `rule_bound` leaves the search gap intact. A search bound cannot settle a failed link or other blocked read.
* For an absent forward target, first check that **every** possible destination table was supplied. If any is absent, following the id gives `missing_table` about the first absent table, without a finding or `cause`. This takes precedence over any outline or `"world"` claim. If all are supplied and any has a window, the target could be outside it. Give `outside_coverage` about the first such table on a dependent read, with no schema finding or `cause`. The id stays in the written list and in `each` keys. The source's position and `incoming_m` do not locate an absent destination. If all possible destination tables are supplied and global, apply the [ordinary missing target check](#what-a-host-does). A supplied target outside the outline is still available. A rejected row still has its own diagnostic.
* Reverse counts, indexed reads and membership need every possible source table. A supplied row with an unknown forward link gives `unknown_incoming` about its source id even if another row definitely links in. Known empty lists add no links. Reading membership on an omitted forward field gives `missing_link`. A missing source table gives `missing_table`. These checks survive cuts.
* Even far inside a window an unseen source might link in from any distance. By default a reverse read with a windowed source gives `outside_coverage` about that table. To recover interior reads, the host can guarantee a maximum distance in meters from 0 through 20000 for a **declaring forward column** with a reverse, such as `frame.posts`. This promise in `incoming_m` applies to every possible source, including inherited kinds and unseen rows. For each link the source must intersect the target footprint expanded by that distance in the target's plane. Supply any unlocatable sources in full. The engine requires that entire expansion inside every windowed source table's outline. An undrawn target needs globally complete sources. Rule search reach, observed link lengths and piece ownership establish no such bound.
* In an edit, omitting a table preserves it. An array supplies the table and replaces rows by id. An empty array supplies it without changing any rows. Removing the last row with `removed` leaves a supplied empty table. To withdraw the table and its rows, use `"post": null` in an edit. A snapshot must omit an unknown table. Recheck dependent reads after either change, including in pieces.
* On an edit, omission preserves the claim, an object replaces it in full and `"covers": null` restores global scope. Reconsider every job on a change. A malformed claim, unknown table or invalid bound refuses the entire edit. On opening a map the refusal code is `invalid_coverage`. The claim is a reserved header and travels in every checked manifest.

The trade-off is lost verdicts near the edge and, without a justified link bound, throughout the window for affected reverse reads. The engine indexes each shell once when it reads the claim. Small interior searches on detailed outlines can finish in one grid lookup. Other checks visit horizontal bands and project only candidate edges. A long footprint near a winding border can still need work proportional to the product of footprint and nearby edge counts, plus arc refinement. With no window there is no outline work. See [bounds, cost and paired park measurements](docs/coverage.md).

## Checked pieces

This is an optional host protocol. The module format, words and ordinary whole-map calls stay the same. The source has one JSON snapshot, including any [coverage claim](#map-coverage). Rules must be deterministic, use handles only as handles and retain no state between judgements. A worker cannot prove that the source itself saw every row. The participants are trusted. [Digests](#what-a-digest-is) detect mix-ups.

* [`lox fuzz`](docs/fuzz.md) uses a separate diagnostic runner that can examine rules before example checks pass. It generates ordinary row maps and adds no guest imports. An external [reference command](docs/fuzz.md#compare-with-a-command) receives one such map per process (`cmd:`) or one `{"id": string, "map": rows}` per line (`stream:`). A stream replies with the matching `id` and `findings` on one line. The shared compiler emits an optional custom section `lox.literals` for this tool, separate from `rule`. Each JSON array entry gives `file`, `line`, `column`, `count`, `of`, `unit`, `factor`, `constant` (the number comes from a file-level definition) and `site` (zero-based code body and byte offset within that body, including locals). Only diagnostic copies use the offsets. An optional `target` describes a drawing for a comparison. It gives `of`, `unit`, the `count` at equality and a positive `step` per unit of change in the comparison. The source entry keeps its original number and offset. The optional section `lox.asks_known` marks rules that explicitly test what is known, even when the compiled operation is an ordinary property read. Its JSON array lists the zero-based indices in `properties` passed to `Thing.knows`. Older modules have an empty marker without the indices. Hosts can ignore or strip both diagnostic sections.
* `lox try` and `lox fuzz` measure branch coverage on a diagnostic copy of the module. Coverage leaves verdicts and the step budget of the original unchanged. The JSON field `branches` contains the total number of sides, every missing side and an incomplete count.
* In a fuzz rule report, `cases` counts original maps exercised, including extra exception cases in the default search. An explicit `--cases` caps the number attempted. If the parent interrupts a judgement, `last` gives its input and `cases` and `refused` give the counts saved before that call. For unreached exceptions, `exceptions.missing` gives the selectors and `action` suggests a larger case limit. `refused` counts ordinary generated maps skipped for schema findings. `first_refusal`, when present, gives the original zero-based `index` and first `finding`. `refused_checks` counts rejected windows and omissions. A refusal after reversing rows or renaming IDs fails that check. An ordinary search without a failure is incomplete if any exception was never reached. If more than half the original maps or more than half the attempts at a check are refused, a search without a failure is incomplete. Deliberate findings under `--faulty` stay in the search.
* Open the compiled rules and measurements. Check examples on their small maps in both orders before admitting a rule. Reject a failed check, an imported search without `reach`, or an observed link outside the inferred set. Examples cannot prove all branches. The engine enforces reach on every search and the piece hosts check all link traversal words at run time, including a count of zero. A breach during work stops the rule on that piece.
* To collect [passing keys](#reports), set `record_passes: true` in each rule's inputs before cutting. Omit it by default. The plan, workers and merger must agree. A comparison blocked by `outside_coverage` gives a gap and contributes no passing key on the worker or in the joined report. Keep a job's `said.passed` even for a job with only passes. A job with no measurements can have status `passed` and no keys. Use the joined report for the final list.
* `inputs` describes each effective rule by id, version, schema, edition, trial status and numbers of first kinds. `each` is a single link property, if any. Follow `links` in any order until there is no new id. They come from module imports and property globals. Embedded numbers without globals and opaque measurements can require all link properties. Include the parents used by `limits_by` on both ends. Keep full rows, including complete shapes for walks along two sides.
* `cut` takes two increasing lists of boundaries, longitude then latitude in integer nanodegrees. It enumerates a job for each rule and first id, including every occurrence of an `each` link in that job. For a link job, `ends` preserves the known target ids in order, including repeated links. The reader can therefore name both subjects of a delivery gap even if no worker replied. Optional `owners` maps first ids to zero-based [longitude cell, latitude cell] pairs. Each index ranges from zero through the number of cuts on that axis. Refuse any other index or an id with no job. The choice applies to every rule on that first id. For other ids use the first drawn position, north or east on ties, and (0, 0) for a thing without positions. Ownership changes scheduling alone. Include all spatial candidates around the whole shape within `reach_um` plus 1 mm, and links from those candidates. With no anchor, search from reachable shapes too. The source checks the forward lists behind reverse links. Expansion can plan rows for branches the rule skips. The first `required` ids in `need` cover the first thing, the ends of `each` and spatial search inputs. The worker needs these before running the job. It checks further linked rows when resolving a list, including a count. Testing membership of a known pair needs only that pair.
* Keep the returned plan. Each manifest binds the snapshot, cuts, budget, rules and owner assignments to jobs, expected ids and revisions. It carries the source's column presence, the declared texts in use and evidence for omitted rows. This includes ids, kinds, usable outlines and known links. For reverse properties the manifest records receiver, property number and source, using the positions of the two ids in the sorted inventory. A worker can therefore detect a lost source even when the local reverse list looks empty. Rebuild plans when updating workers. Send it with its list of opaque JSON strings, one per row. Keep receipt fields in the order the worker returns them, including the evidence for notes. `work` checks rows before running a job and checks its reads afterwards. `join` checks the inventory and the digest of each answer against its manifest. For jobs that check links on demand the answer digest also binds a partial delivery to the rows received. Stale, extra, repeated, changed and misplaced deliveries are errors. Replan after edits.
* `jobs` is in source order. Each answer has an ordinal, a zero-based rule index, first id and status `passed`, `findings` or `no_verdict`. Inspect `reason`, `missing` (row ids or table names), `stopped` (detail) and `said` (engine results). A gap takes precedence over findings on other occurrences. Those findings remain in `said`. A missing value can have no missing row. `missing_rows` lists every absent requirement, `missing_piece` the planned inputs, `missing_reply` a lost answer. `bad_row` marks a rejected first id. `missing_thing` names missing link targets or omitted spatial candidates. `missing_table` names a required table absent from the snapshot. An explicit empty table is complete within its scope. `outside_coverage` names the table whose window is insufficient. `unknown_incoming` identifies a source whose destinations are unknown. Workers consult the signed evidence when reading a reverse list, even if the source lies outside the piece. `input_budget` names the first obstruction found when expansion ran out.
* `report` uses the usual host assembly. Preserve the original order among equal keys. Merge observations for profile notes before wording them. With complete evidence and successful execution in both modes, the reports have the same bytes in that host. On incomplete delivery read the job answers too. Planning and delivery holes add gaps. A stopped rule contributes no partial findings to the report, even from other workers.

The native host applies its aggregate fuel allowance per piece. A rule can exhaust the allowance at different jobs in the two modes. A host that needs the whole-map fuel outcome must run whole. There is no rule word for a map-wide count or stable row number. A rule can count a list it was given.

See the [design](bench/pieces/design.md) and [host calls](docs/wiki/Hosts.md#checked-pieces).

## What a module has

It exports `memory` and `judge(first: i32, second: i32) -> i32`. `first` is the number of a thing, and `second` that of the other end of a link, or -1. A host calls nothing else, so what has to be ready before is made in the first `judge`, or by the `start` of the module. That runs before a map is there too, when the module is loaded, and then none of its texts is on the map.

It may import these, and nothing else:

| From | Name | Kind | What it is |
| --- | --- | --- | --- |
| `core` | a word | function | What `each_word` in [`engine/src/session.rs`](engine/src/session.rs) lists. What those in [`schema/src/engine.toml`](schema/src/engine.toml) take and give stands there, and is [the same as for a measurement](#measurements-in-a-module-of-their-own): NaN or -1 if nobody knows, and +∞ or -2 for none. `near_place(place, kinds, within)` and `near_thing(thing, kinds, within)` give a list of things, the nearest first and then by their id. `kinds` is a list with the numbers of the kinds that are wanted, and `within` is in micrometers. `line_new()` gives a line without positions, which is not on the map, and `line_add(line, place)` puts a place at its end and gives how many there are, or -1 with the reason `too_short` if it lies more than 20 km from the first one. Its number is 2^30 or above, where no thing has one. It is a line for each word but `near_place` and `near_thing`, with -1 as its kind, and gone at the next judgement |
| `property` | `0`, `1`, … | `i32` | The number of each of `properties` |
| `kind` | `0`, `1`, … | `i64` | A bit for each kind of thing that is one of `kinds` |
| `text` | `0`, `1`, … | `i32` | The number of each of `texts` on the open map, or -3 less its place in the list |
| `measure` | a name in `measures` | function | [A measurement](#measurements-in-a-module-of-their-own) |
| `text` | `number` | function, `i32` to `i32` | The same for the place in `texts`, if a compiler cannot name a global of the host |

The digest of the schema fixes the numbers of its properties and of its kinds, so a module can also have them in its code: a kind is its `number` in what `lox-schema layout` prints. Its `properties` are then all those of the schema, in their order, and `kinds` is empty.

`judge` gives back

- **0: it measured something.** The host asks the engine whether that is a finding.
- **1: end of call.** Compare any measurements staged with `emit`. Without any, there is nothing to measure.
- **2: no verdict.**
- **Below 0: it stopped**, and the host refuses the rule. Without the sign, the number is `reason << 24 | file << 16 | line`. The module producer assigns reasons 1 through 127. For Python and TypeScript, show the [compiler's explanation](digest/src/module.rs) at that file and line. A more specific engine error takes precedence, including the partner id and how to give each crossing a distinct place for a repeated emission. Preserve unfamiliar module codes.

Its memory then has, at these bytes, little-endian:

| At | Type | For | What |
| --- | --- | --- | --- |
| 16 | `f64`, or `i64` if the limit is a whole number | 0 | The value, in the smallest unit |
| 24 | `i32` | 0 | The place that a finding points at. Below 0: the first position of `first` or [no pin](#findings-without-a-map-pin) |
| 28 | `i32` | 0 | Below 1: nothing more to show. Else the address of a list: how many (`i32`), 4 bytes of anything, the address (`i32`) of the entries. Each has 16 bytes: the number in `labels`, and at 8 the place |
| 32 | `i32` | 2 | The reason: 0 `missing_value`, 1 `missing_link`, 2 `missing_thing`, 3 `missing_height`, 4 `too_short`, 5 `not_in_data`, 6 as a measurement said, 7 `beyond_reach`, 8 `arithmetic`, 9 `cannot_measure`, 10 `horizon` |
| 36 | `i32` | 2 | What the next number is: 0 a text, 1 a thing, 2 a thing that lacks a property |
| 40 | `i32` | 2 | That text or thing. For 6: what `why` gave, and the other two do not matter |
| 44 | `i32` | 2 | That property, by its place in `properties` |

It can also trap. Then the host refuses the rule too, and says why if the memory has it: at byte 48 an `i32` that is `file << 16 | line`, with the place in `files`, and at 52 the address of a text in UTF-8 that ends with a 0. Both are 0 if nobody knows.

The optional `.debug_lox` custom section containing the ASCII byte `1` identifies a build with answer locations for [`lox explain`](docs/explain.md). For a measurement or gap, including `emit` and `emit_gap`, the low 24 bits of the word at 56 give `file << 16 | line`. Line zero means unknown. The explanation host also supplies the private import `debug.fault(i32)` to capture the call path before a failure returns. Ordinary builds need neither.

**A host starts the module anew for each map**, also for the same one after an edit, and for each example. The numbers of things and texts are those of one map, so what a module kept would mean something else on the next.

A module must not keep anything from one call to the next on the same map either: a host may judge in any order, and again. **No host here prevents it.** Calls on one map share the started module and its memory, and what one call wrote there the next can read. A host can rule that out if it starts the rule and its measurement modules afresh for each call, also for each occurrence of a link that is judged: one first thing can take several calls. The hosts here judge each example forwards and then backwards, which finds much of it and not all.

A host may set limits. [`host/`](host/src/lib.rs) takes modules of 4 MiB and gives them 32 MiB of memory. A rule has `STEPS`, and `STEPS_EACH` more for each first thing, for one pass over a map, or for each piece of its own in [pieces](#checked-pieces). Each call has the smaller of `STEPS` and what is left, and each word counts for 5,000 of them. A reason in `budgets.toml` raises both. It does not limit how long a module takes to compile, or how long a word takes on a very large map: whoever judges with modules of strangers does it in a process that can be stopped. A page sets no limit of its own.

For a native snapshot, `lox-judge --rule-steps N` lowers each rule's
aggregate allowance on the map after the examples. A named
`--rule-steps ID=N` overrides the command's default for that rule. The
usual per-call and total ceilings still apply. With an explicit cap,
running out of guest fuel sets the rule aside, drops all its partial
answers and records one open gap with `reason` of `budget`, `about` null,
an empty `subjects` list and just the escaped rule id for `key`. Trial
rules do this under `tried`. The host goes on to the other rules.
This is a work limit. A single native measurement can take time between
fuel checks.

`lox-judge --jobs N` schedules whole rules over one immutable map.
`auto` uses available parallelism. A single worker is the default.
Subject order and fuel accounting stay local to the rule. Keep input
order among ties in the final report, regardless of completion order.
`--spill DIR` writes tentative sorted batches on local disk. Discard
every batch from a stopped rule. Merge successful batches in the usual
JSON order. This option needs a writable directory and JSON output.
`--timings` writes diagnostic JSON lines on stderr, outside the report.
For global typed snapshots the native command also accepts
[packed rows](docs/tables.md#packed-snapshots-for-the-native-judge) with
`--packed`. The rule interface and units stay the same.

## What a word gives

`emit(other: i32, value: f64, place: i32) -> i32` saves the judged subjects, one target, the reading and names added since the last emission. Give a finite value in the smallest unit, a whole number for counts, and a pin or −1 for the default. `emit_show(label: i32, place: i32) -> i32` adds a shown place to the latest measurement, using the index in `labels`.

To isolate a partner's reads, first call `emit_begin(other, along)`. Pass −1 for `along` or a place on the first judged thing to identify the occurrence. Close exactly once with `emit(-1, value, place)` or `emit_gap(reason, about, subject, property)`. These imports return i32 and use i32 arguments except the f64 reading. The gap uses the same four fields as a return of 2, including a module-local property index. A local gap consumes the names and additional readings of just this emission. It keeps the reason and any schema cause. Even an absent column gets a key here.

The emission words return zero on success. Bad arguments, nesting, an unfinished emission or a duplicate invalidate the rule. One target may occur several times in a call only with distinct explicit stations, including gaps and passing readings. Finish the call with 1. A return of 0 after emitting is an error. A return of 2 cancels all pending answers for this call. An empty return with no emissions still represents a search that found no candidates.

`knows_height(ticket, place) -> i32` checks the same survey and owner as `geometry_height`. It gives 1 when the sample or interpolation exists, 0 for missing or rejected survey data, without creating a gap. A wrong ticket or foreign place is an error.

Python's [`each=pairs(…)`](docs/plain-checks.md#judge-a-pair) compiles to a rule on the first kind with a null `link`. The search imports `near_pair(thing, kinds, within)` with the signature of `near_thing`. The answer uses `emit` for a reading and `emit_decided` for a decision or a recorded skip. A single kind adds the same `precedes` test as a loop with `once_per_pair=True`. Two disjoint kinds keep argument order. The radius supplies `reach`.

Every pair rule requires format 4. The 0.1.1 reader knows neither the `near_pair` import nor the optional `rule.distance_limits` field. The latter lists the limits compared directly with the pair distance. Their values, range ends, exceptions and profile edits must fit within `reach`, with another half step for rounded `>` and `<=` comparisons.

For a same-kind pair the spatial index supplies candidates beyond the boundary. The shorter of the distances measured from the two ends decides membership and supplies `thing_distance` in either order within that judgement. Coverage and reach still use the declared radius. Ordinary `near_thing` and two-kind pairs keep the first end's plane.

`precedes(one, other) -> i32` compares map identities in ascending UTF-8 byte order, returning 1 for strict precedence and 0 otherwise. It reveals no id. A symmetric search guards its emissions with this test. Only the earlier end owns the pair. For an explicit selection, Python's `Judge.some` and `Judge.again` give the session the selected first ids for that batch. If the judged end is later and the owner is outside the selection, the engine records a gap on the owner's usual pair key with `reason` equal to `owner_not_selected` and the owner id in `about`. This never creates a passing key. Selected calls bypass whole-map replay. Whole sweeps, incremental updates and workers have no such selection. A neighbour in a piece can be read without being judged there. Assigning a job to a different piece never transfers the pair. If a search crosses the survey edge it stops before `precedes` can be called. The gap then names the searching end and table. There is no pair key for an unseen owner.

A checked zero divisor, negative square-root input or nonpositive logarithm input can give reason 8. The gap can name the thing whose calculation failed in `about`. Use 9 when the author knows this particular measurement cannot be made. Hosts must still refuse a trap, a negative return, a bad index or an invalid result.

With `[quantity.Angle]` the schema writer supplies the ordinary quantity
`"Angle": {"mdeg": 1, "deg": 1000}` unless units are explicit. The
[corner and angle helpers](docs/geometry.md#turns-at-corners) retain
f64 millidegrees. `angle_between` uses `turn_deg`. Adding a quantity
to an existing layout changes its digest as usual.

`turns` imports one additional word,
`vertex_turn_deg(line: i32, spot: i32) -> f64`. Supply a vertex of the
line. It returns a signed turn in degrees in (−180, 180], right positive.
Consecutive equal longitude and latitude count once at the first copy.
Endpoints and later copies give positive infinity. A distinct leg with
no bearing, or a line with no direction, gives NaN with reason `too_short`.
Modules importing this word need an updated host. Core revision and
format both stay at 3. Existing 0.1.0 modules run unchanged with their
original layouts and measurements.

A module can import `natural_log(value: f64) -> f64` to calculate the natural logarithm after checking the argument.

Search reach is stored in whole micrometers. Allow half a micrometer
for this rounding. A pin between vertices may move when placed back
on the map grid. Within the 1 mm piece margin, accept a displaced pin
up to 200 µm beyond reach only if the station before rounding is proved
within reach. Reserve 2 nm for rounding in that proof. Charge the full
offset of a drawn vertex or linked drawing.
This does not enlarge the search radius or the survey window. A negative
radius gives an empty search.

A tolerance may admit a possible fault or leave a gap. It must never
turn uncertainty about a breach into a pass. A rule that can use the
measurement in either direction needs a definite value or an open gap.
Apply this after choosing the documented grid and comparison unit. Do
not widen a passing interval to hide numerical disagreement.

`crossings` distinguishes exact stations along the first drawing, even
when two stations round to the same map pin. They can have different
heights. Such interior stations on one edge give separate occurrences
of the same public key, just like repeated links. Preserve them all,
even when one passes and the other fails. Within a crossing list the
order along the edge identifies each occurrence, independently of
emission order. Emitting the same occurrence twice stops the rule.

A pin halfway along a chord between endpoints of equal absolute
latitude lies on the bisecting meridian. Round an exact half
nanodegree away from zero, then wrap +180° to −180°. At a pole the
longitude is zero. A later nearest-point query uses this rounded pin.

For adjacent edges, `own_crossings` reports the turn once for an exact reversal of any length or when the shorter edge runs back more than 0.1 mm along the longer one and stays within 0.1 mm of it.

On a line made with `line_new` and `line_add`, repeating the start closes the walk. The last nonempty edge then neighbours the first. The [park's strip measurement](docs/wiki/Engine.md#does-a-strip-enclose-one-area) uses this to include both joins in one call to `own_crossings`.

**Lines through places**

Python `line_through(places)`, TypeScript `lineThrough(places)` and Rust
`line_through(places)?` use `line_new`, `line_extend` and `line_has_extent`.
A successful extension opts that line into route evidence and
source-specific missing heights. Other lines in the same judgement
keep their own behaviour. Format 3 and core
revision 3 still apply. Earlier hosts refuse the unknown import.

`line_extend(line, first, last) -> i32` appends an inclusive run of
one to 256 consecutive live place handles, in increasing handle order.
For one place pass its handle twice. Combine only handles seen in that
order. Repeat, skip or reverse by starting another run. A generator
appends before asking for its next place. Each call costs one core word.
The result is the new vertex count or −1. Only the distance failure
sets a reason. Discard the entire line after any failure.

Use live places, including places on different things or other
temporary lines. A named survey vertex is a different type. Fewer than two places stops the rule, as does an invalid handle.
An append beyond 20 km by chord from the first place gives `too_short`
about the offending source. Never judge a prefix after failure.

Keep repeats, including a closing copy. Check the whole path once with
`line_has_extent(line) -> i32`. It gives 1 for two or more distinct
plan positions, 0 for a collapsed path and −1 for an invalid temporary
line or fewer than two vertices. If every place measures zero
in plan from the first, give `too_short` about the first source. Even
distinct longitudes can coincide on the micrometre grid near a pole.
Test the extent of individual sides separately when they must be lines
in their own right. Use the places' map positions, independent of which
planes produced them. Length sums chords. For self contacts use the
judgement plane, falling back to the plane of the first place when
over 20 km from home. No survey window is needed to join known places.
A nearby search, including an optional one, from the line or a place
on it stops the rule. Use original drawings for searches and stations.

Copy the height at each input station, rounded to whole micrometres,
halves away from zero. Interpolation needs both observations. Preserve
missing samples and broken surveys for height profiles. A required
missing sample gives `missing_height` with its source drawing in `about`,
even through a second construction. If both ends are missing, use the
first required sample in walking order. Construction
does no datum conversion. Only compare heights in a common datum.
The plan works without heights.

Rust's `AnyLine::through(places)?` retains the 0.1.0 contract. It uses
one `line_add` per place and accepts coincident positions. On a line
built with `line_add` alone a profile reports `missing_height` about
the first judged thing. These appends produce no individual reads in
`explain`. As before, `own_crossings` records the walk it examined.

A finding pinned to a line built with `line_extend` adds `constructed`,
the ordered list of positions in the same integer nanodegree objects
as `at`. For a finding with `no_place`, take the line of the first
shown place on such a line, in label order. The place stays in
`shown` and `at` stays null. A line made with `line_add` alone keeps
the original pin without a route, even inside a measurement. Replay compares the whole
report, including the presence or absence of the route. The pin and
route add no subjects or key parts. The judged ids, emission target
and explicit names still apply.
A temporary line has no map id. For diagnostics the source of a vertex
is its original drawing and that of an interior place follows the
preceding vertex. This does not put a join on that drawing.

`distance_to_thing(place, thing)`, `thing_distance(one, other)` and `border_distance(area, place)` take two i32 handles and return f64 micrometers. They measure in the search plane of the place or the first drawing, before making a pin. Contact, intersection and containment give zero. The border word measures only the closed outline, even from inside. A place lies on its own drawing at distance zero. A drawing has zero distance to itself, though `near_thing` excludes it. For distinct available drawings a successful search includes the requested neighbour exactly when the distance is at most the radius. An absent optional drawing blocks the read as [above](#optional-drawings). A separation outside the local plane gives NaN with `too_short`. Measuring two known operands needs no search reach or coverage.

`line_nearest` and `border_nearest` choose the minimum unrounded
binary64 distance on the projected micrometre grid, then the lowest
edge index. An off-line `length_before` or `line_direction_deg` uses that
same strict projection. The map grid can break a tie in a drawing.

For display, `nearest_pin(drawing, spot) -> i32` takes two i32 handles
and returns a place. Project onto the first edge in drawing order
within about a third of a millimetre of the strict minimum. An
edge within the 0.32 mm cutoff always counts, and rounding can admit one
beyond it by less than 0.0001 µm.
All languages agree on the native host and the page. Count the closing
edge last. Use the closest fraction on the chosen edge. A single
point gives itself. As for a border pin, no positions or a first vertex
over 20 km away gives −1 with `too_short`. Keep the strict scalar for
comparisons. A pin used in a later operation is a real place and can
change the answer. See [the choice of margin](docs/nearest.md).

**Areas** use the even-odd rule. Crossing a drawn edge toggles membership in the interior. Both words use the plane at the first position of the area. `area_holds` includes the border, even where an edge is retraced. `area_size` measures the fill in square meters. The border contributes zero size.

A word takes numbers and gives one: of a thing, a place, a kind or a text, a count, or a length in micrometers. What nobody knows is no number (NaN), or -1. That there is none is infinity from `number_of`, -2 from `text_of`, and 0 links. A list lies in the engine, which does not know what is in it: `list_new` gives its number, `list_add` puts one more at its end, and `list_count` and `list_at` read it. Places, lists and reasons are gone when the next judgement begins, and their numbers do not come again soon. For a direct loop over neighbours, read `list_at` from zero until NaN. Counting, materialising, or stepping beyond the known prefix of an incomplete search prevents a verdict. The prefix ends at the first possible missing neighbour in distance and id order. A search beyond [map coverage](#map-coverage) has no prefix. The text above each word in [`engine/src/session.rs`](engine/src/session.rs) says it.

For a quantity in a map row, the engine multiplies the number and unit factor as `f64` and rounds that product to the nearest whole base unit, with exact halves away from zero. A half in decimal can fall just to one side in binary. To preserve decimal rounding, supply a whole count in the base unit.

### Text tests

`core.text_contains`, `core.text_starts_with` and `core.text_ends_with`
take `(text, part, bytes)` and return 1 or 0. All numbers are `i32`.
During a judgement, pass −1 for `bytes` to compare two text numbers.
Nonnegative numbers index the selected map. −3 minus an index names
a literal in the **judged rule** even if it never appears as a complete
map value. A measurement must not use a negative number for its own
literal. Handle missing (−1) and null (−2) before calling.

For a pattern outside that table, pass zero for `part` and an engine
list of whole UTF-8 bytes for `bytes`. Rust sends at most 4097 entries.
Bad handles, malformed UTF-8 and invalid byte values invalidate the rule.
An oversized list needs only its length checked.

Compare exact contiguous UTF-8 bytes, anchored at the indicated end
where applicable. No case folding or normalization. Check both lengths
first. Over 4096 bytes on either side blocks this read with `cannot_measure`
about `text over 4096 UTF-8 bytes`, including inside one emission. Within
that bound an empty pattern matches every text. Use the usual `read_status`
protocol on failure. Map text stays in the engine. Each search is bounded
by the two lengths and costs the usual native 5000 steps per word,
including each list operation. Python and TypeScript modules also prepay
8192 of their own steps per test before the call in either host.

Format 3 and core revision 3 stay the same. Modules from 0.1.0 still run
unchanged with their matching layout and measurements. A module importing
these words needs an engine that supplies them.

## Measurements in a module of their own

A schema can declare measurements that the engine does not have, such as `sag`, and rules in every language call the same module:

```toml
[measure.sag]
about = "How far a rope hangs below the straight line between its ends."
takes = { rope = "Rope" }
gives = "Length"
```

The module exports `memory` and a function for each, under its name. It takes one to eight values, in this order, and gives one:

| Declared as | Type | Not known | None, if `may_be_none = true` |
| --- | --- | --- | --- |
| A quantity, `number`, `whole number` | `f64`, a quantity in its smallest unit | NaN | +∞ |
| `yes or no` | `i32`, 0 or 1 | -1 | -2 |
| A kind, `Point`, `Line`, `Area`, `Thing`, or `Place` | `i32`, its number | -1 | -2 |
| `{ list = … }` of one of these | `i32`, the number of a list, where every entry is an `f64` | -1 | Never: it is empty |

- **It gets only what is known**, and gives nothing else than this table has. Whoever calls stops at anything else. If there is no finite number, the module traps, with bytes 48 and 52 as a rule has them.
- **If it does not know**, it calls `unknown(reason, about, subject, property)` before it answers. These are the numbers that a rule leaves at 32 to 44, but `about` is 1 or 2, since a text has a number in one module only, and `property` is its number in the schema.
- **Whoever calls it** asks `why()` before and throws that away, and again after an answer that is not known. That gives the number of the reason, or -1: then the measurement has a fault, and the rule stops. The rule hands the number on as reason 6, or goes on without the value.
- **It may import** what a rule may, but nothing from `measure`. It keeps nothing from one call to the next.

It says about itself, in the custom section `measures`:

```json
{
  "format": 3, "words_of_core": 3, "schema": "81c1a52f5a0be8ad",
  "properties": [], "kinds": [], "texts": [], "files": ["measures/ropes.rs"],
  "quantities": { "Length": { "um": 1, "mm": 1000 } },
  "measures": { "sag": { "takes": ["Rope"], "gives": "Length", "may_be_none": false } }
}
```

`schema` can be `null` if `properties` and `kinds` are empty and its code has no number of either. Then it fits every schema that declares the same. `quantities` has how it counts each one that it takes or gives. `lox-schema` looks for built modules in `measures/` beside the schema, and writes the digest of the bytes into the layout as the `edition` of each measurement in them.

A host gives the bytes to `open_measures`, which refuses another edition than the layout has, and gets from `measures_facts` and `measures_texts` what the module imports. `measures` in the facts of a rule and in those of a module has a name and an edition: **both have to be the same**, or they were opened for two layouts. The host starts the module together with each rule that calls it, anew for each map, and links the functions directly.

## What a host does

1. Before its first map, a rule has to say what its examples expect: `example_count`, `example_open` and `example_differs` go around the steps below. A rule without examples is refused here. That they hold does not say that the rule is right, only that the module does what its author wrote down.
2. `open_rule` with the layout of the schema, the text above, a newer file beside the rule and a profile, both empty if there is none. It says what does not fit. `rule_facts` has the numbers for the imports, and `version`, `trial` and `when`.
3. Before judging a map and after each edit, call `rule_texts` for the `text` globals. It requires every starting table, including an explicit `[]` for a known empty table. Hosts that report `missing_tables` separately call `report_texts` to judge partial maps. Both check the schema even if a rule has no texts. Start the measurements named in the facts before starting the rule module.
4. For each id from `subjects` with the list of `kinds` in the facts, including rejected subjects once per rule, call `judge_begin`, which says how many times to judge, and for each `judge_at`, which gives the other end, or -2 to go on. Where the rule is off, it is not asked at all.
On a stopped search, read `near_error()` before leaving the judgement
(the web command is `near_error`). It gives the search distance and the
missing or insufficient reach, or identifies an invalid search origin.
Keep `beyond_reach` for a valid origin too far from the judged thing.

5. The rule measures. For 0: `judge_shows` for each place to show, then `judge_measured`, which gives 1 for a finding and 0 if it passes. A comparison without a verdict gives 2. See [joint decisions](#flags-and-additional-numbers). For 1 call `judge_emitted(rule)`. It gives 0 for an empty call, otherwise one plus the number of comparisons without a verdict. Test each value with the same limits as for 0. For format 4 return codes 3, 4 and 5 call [`judge_decided`](#decisions). For 2: `judge_gap`, with the number of the property that `properties` of the facts has at the place that the module gave.
6. `judge_said` returns findings with severities, gaps and counts for absent columns. Merge the validation findings once per map. A rejected first id gets a gap at `judge_begin`. A link read, including a count or an exception lookup, and a nearby search can also leave the judgement without a verdict, even when a module finishes with no measurement.
7. What a rule on trial says goes into a report of its own, `tried`, with findings, gaps and what stopped. It is there to be seen, and never makes a command fail.

The engine adds each broken promise once to `findings` with a `schema.` rule,
`key`, `subjects`, `property`, `found`, `expected`, `severity` and `detail`.
Both rejected rows and unreadable cells on live rows carry the one-based
source `row`. A gap caused by the finding names its key in `cause`. A usable plan can still be measured after a bad survey.

Each anonymous occurrence has its own key. Later submissions include the
edit number because row numbers start again. A new valid id accounts for one
occurrence of the same kind with an exact match on all other fields, including
the named drawing and every height. Without a usable drawing the evidence
remains until the next snapshot or withdrawal of that table.

A refused map has one problem with `fatal: true`. It keeps the code and key, with nulls for unavailable fields. All verdict lists are empty.

Forward lists preserve written order and repetitions. A reverse property
gives each distinct source once in ascending byte order of its map id,
including any prefix. This applies to both `link_count` and `link_at`.
In 0.1.x the named source kind resolves the forward property. Both the
reverse scan and its coverage check use every concrete table with that
property number, including siblings that inherit it. For example, naming
Net to reverse `Frame.posts` also requires coverage for Slide. Declare
Frame to let generated accessors accept both kinds.

`incoming(thing, property) -> i32` takes two i32 arguments and returns a
judgement-local list handle for `list_count` and `list_at`. Require a reverse
property of this kind. Give the source thing once per matching forward entry,
in increasing concrete kind number, live table row order and forward list
order. Apply the same evidence and resolution checks as `link_count`, including
on an empty result. Check `read_status` on failure (−1) before resuming.
Plan and observe the property like `link_at`, including in measurements.
Checked pieces bind the table position into each opaque row's revision
and restore order before connecting links. Recut when updating workers.
This additional import keeps format 3 and core revision 3. An older host
cannot instantiate a rule that uses it.

The core import `links_to(thing, property, other) -> i32` takes three i32 values.
It tests membership by id, returning 1 for yes, 0 for no and −1 for unknown.
The link must be supplied and meet its minimum length. A reverse list requires
the same coverage evidence as a count. The other targets can be rejected.
Following the list, including taking its length as things, still needs the targets. Plan and record the
property read on a worker as for `link_at`.

`written(thing, property) -> i32` counts entries in a forward list, repeats
included, without checking minimum length or resolving ids. An empty list
gives zero, an absent list gives −1. Only the source is a dependency. This
import alone adds no link expansion to piece inputs. For a forward list,
`frame.knows(Frame.posts)` in Python, `frame.knows("posts")` in TypeScript and
`frame.knows(Frame::POSTS)` in Rust test whether `written` is nonnegative.
They give false for an omitted list and true even for an empty list.
Membership still requires the schema minimum.

A forward `link` or `links` with `required = true` needs at least one written
id on each source row. Use the existing layout fields `required` and
`severity` (default `error`). Refuse a required reverse or optional link.
`at_least` on a list still sets a separate minimum for reads. For example
one id meets the load check even if a read needs two.

Reject a row without an entry as for a bad drawing. Report
`schema.required_link` with `found` null for an omitted list and `[]` for a
known empty list (including list null). Preserve that distinction for
incoming links. An omitted list can block a reverse read with a schema
gap citing the rejection. A known empty list contributes no incoming ids.
A rejected first subject gets a `schema` gap citing the
finding even if the rule never reads the field. A drawn example can
expect that gap. Apply the same check on replacement rows and typed loads.

If the same row also lacks an optional drawing, the link rejection still
explains the gap on that row. A neighbour's search treats the row as
[undrawn](#optional-drawings). It keeps breaches and gives `missing_value`
for a would-be pass. The drawn-only search skips it.

A written id satisfies the requirement regardless of destination coverage.
A successful list read therefore has index zero. Resolution can still fail.

Format 3, core revision 3 and the imports stay unchanged. Existing 0.1.0
modules run with their matching layouts. Opting in changes the schema
digest. Rebuild together and use a host that accepts required links.

When every possible destination table is supplied (even as `[]`) and global,
report `schema.missing_target`
once per forward property naming an absent id. Include the source id,
row and property. Keep the source, its drawing and
every written entry. A read requiring an absent target gives a `schema` gap
about the target with the finding's key in `cause`. For a rejected target of
a permitted kind, use that target's own finding. With `each`, judge the other
occurrences independently. A known id cannot introduce uncertainty about
incoming links to another id. A wrong-kind target still rejects the source.

Drawn examples supply every table with global scope. For an absent or windowed
destination see [map coverage](#map-coverage). A piece job includes absent
ids encountered in link expansion in `absent`. They need no row. The worker checks reads against
these ids as well as `need` and the manifest's rejected rows. A lost row on a link
the job never follows does not by itself give a delivery gap. See
[checked pieces](#checked-pieces).

The judge commands return 2 for usage or setup errors, 3 for a refused map, 1 for a rule set aside,
4 for findings and 0 otherwise, in that order. Loaded trials do not affect the status.

**If something goes wrong, there is no answer.** `judge_begin`, `judge_shows`, `judge_measured`, `judge_emitted` and `judge_gap` give -1 if the engine refuses what they got, and then `judge_said` is an error that says why. If the module stops, or its answer cannot be read, the host calls `judge_said` too and throws away what it gives, or it would come with the next map.

### Reports

In [Python folder builds](docs/many-rules.md), the source command can set a file
aside before loading a module. Its `stopped` entry has `file`, `why` and `rule`
(null if the id is unknown). Files with duplicate ids are all set aside.
The builder checks literal ids even when a file fails type checking.
Build failures count as active stops even if the file requests a trial.
The judge still runs the other modules. A refused map takes precedence.

Optional top-level `missing_tables` maps each absent concrete starting table to the sorted, distinct ids of its rules, including trials. Omit it when there are none. An explicit `[]` supplies a table. Use the source map even when a checked plan has no jobs. The notice adds no verdict and leaves exit status unchanged.

`builds` maps each loaded rule id (including trials and stops) to its declared `version` and a `module` digest of the exact bytes loaded. A source run adds `source` for the rule file alone. Interpreted rules omit `module`. Both digests use FNV-1a over the bytes, in 16 lowercase hex digits. A refused map has empty `builds`. Older reports can omit it.

The [lox command](docs/command.md) adds a `cli` object beside the result fields for `lox --json judge` and automatic agent responses. The `cli.version` field identifies the package. The local `lox judge --json` writes a portable report whose decision findings omit the numeric fields that 0.1.0 readers expect. The optional `unmeasured` list records no calls or only empty returns. Neither `cli` nor `unmeasured` is part of portable data or kept answers. Only full reports can be compared. A response with `cli.page` is a slice.

The [shadow command](docs/results.md#try-a-candidate-folder) compares two full reports under `active` and `candidate`. Its comparison belongs to the CLI.

Source runs of `lox judge` add `map_digest`, the same digest over the exact bytes of the map file, even on refusal if the file was readable as UTF-8. This identifies an input for replay. It does not authenticate a report.

The [inspection file](docs/report-file.md) and its optional [Louvre page](docs/louvre.md) can show different samples of the results. Both count the whole run.

Both `findings` and `gaps`, including those in `tried`, give `rule`, `key` and `subjects`. The ordered ids start with the judged thing or both known ends of a link. An emitted target follows unless already named, then any extra names. The key joins the rule id and judged ids with `/`. A target list starts with `@` and uses `/` between targets. Thus `post.near/A/B@C` judges A and B, while `post.near/A@B/C` judges only A. The current `emit` takes one target per measurement. In every id, including the rule id, escape `%` as `%25`, `/` as `%2F`, `@` as `%40` and `#` as `%23`. An explicit station adds `#i` for vertex `i` or `#i:lon:lat` inside the segment from vertex `i`. Indices are zero-based on the first judged drawing and coordinates are signed integer nanodegrees. Split off the optional station first, then split at `@` and `/` before decoding, keep empty parts and decode exactly once. An absent `@` means no targets. A trailing `@` means one empty target. Extra names never change the key. Preserve repeated occurrences. A gap also gives `reason` and `about`. Sort findings by key and gaps by rule, key, reason and about, stably. Keep counts for `not_in_data` separate.

An omitted or null drawing gives no vertices. With `required = false`
the row stays live and `geometry_of` answers −1 for that property.
A rule needing the drawing must give a gap. A required drawing that
is missing and a supplied drawing with too few vertices both give
`schema.geometry`. A missing height alone leaves the plan available.
[Table imports](docs/tables.md#when-a-drawing-is-missing) apply the
same checks to omitted columns and null cells. Strict imports refuse
bad rows. Packed rows reserve a zero vertex count for absence.

For [table imports](docs/tables.md#when-each-table-starts-at-1), `Table.prefix` is literal. Apply it before checking global id uniqueness and to each incoming link after finding its unique compatible source row. Reject ambiguous links. The Python adapter keeps map ids in `subjects` and adds an aligned `sources` list of concrete table names (`kind`) and original `id` values on findings and gaps. The native boundary and Arrow use decimal text with `integer = true` for integer ids. A subject without a source occupies a null slot.

For a pin on a line built with `line_extend`, `constructed` gives the ordered vertices.
With `no_place` or a gap for a missing default pin, it gives the vertices of the first such line in `shown` by label.
Each vertex has `lat_ndeg` and `lon_ndeg`. The vertices do not change the key or subjects.

Format 4 also permits return code 5 for an explicit skip on either kind of
rule. Use the same reason index as for failure, with no pin or shown places.
A skip gives neither a pass nor a gap. It cannot cancel a blocked read.
Use `--record-skips`, `judge_skips(rule, 1)` or `recordSkips` to request
`skipped` alongside findings in both parts of the report. Each entry gives
`rule`, `key`, `subjects` and `reason`. Sort by key, keeping repeats in order.
Use `record_skips` in checked inputs and kept settings, omitted when false.
An empty return carries no reason. Explain includes an explicit skip even
when collection was off.

By default the report omits `passed`. To collect it, call `judge_passes(rule, 1)` before judging each rule. Zero disables it. This is a host call. A rule module has no access to it. Like findings, `judge_said` drains the list. With recording on, both the main report and `tried` include `passed` as an array of strings, empty if there are none, even for a refused map. Sort by Unicode code point, retaining repeats. Exit status is unchanged.

Each passing comparison contributes exactly the key a finding would have had. This includes each linked occurrence, each emitted target with its optional station and each reading compared again under current settings. A band gives one key for a passing value. A bound contributes a pass only when every completion passes. A disabled check, an empty return with no emissions, a gap and an absent column give no key. A later rule gap cancels pending emissions. A gap comparing one completed emission leaves the others intact. Discard the entire rule's list on a stop, including results from other pieces. Schema checks never contribute keys.

For a rule with any exact quantity or any rounding step larger than one
named unit, a finding gives `limit.comparison`
as `exact`, `rounded` or `count` for the reported reading. `measured` is
a JSON number in `unit` and may have a fraction. A recorded pass for
such a rule adds one entry in `pass_readings` with `key` and `readings`
in declaration order. Keep repeated keys in the same order as `passed`.
Each reading gives `name`, `sense`, `comparison`, `measured`, `unit`,
optional `bound` and the distinct active `limits` across all cases and
ends. Each limit gives `value` and, for a band, `upper` as numbers.
For a step larger than one unit, the finding's `limit` and the corresponding
pass reading each give `round_to` as a count in `unit`.
Omit an empty `pass_readings` list. Apply the same rules to `tried`.

In an example name the whole link or emission after the rule prefix. See [the report guide](docs/results.md).

`example_open` makes a map and selects it. The host drops it, and selects its own again.

After `judge_reads(rule, 1)`, `judge_said` also has the things that were read since the last time. A host that judges again only what an edit touched asks after each thing. What came near was not read before, so after the edit, with that map open, it also asks `judge_near(rule, thing)` for each thing that changed, and judges again whoever read one of those. In a page it is `call("judge_near", "[rule, thing]")`.

In a page, what takes or gives a text is `call(name, text, number)`, and `open_measures` is `measures(layout, bytes)`: see [`page/core.mjs`](page/core.mjs). The answer is JSON, `[true, what it gives]` or `[false, "what is wrong"]`.

## Kept runs

A [kept judgement](docs/keep.md) has its own format number, independent of
the schema and module formats. Only format 1 is defined. The first line is
a UTF-8 JSON object with `format`, `engine` (the release of the engine) and
`parts`. Releases up to 0.2.0 wrote `0.0.1` there. Each part has `name`,
`bytes` and `digest` (FNV-1a as for builds, over the uncompressed bytes). After LF comes one zlib stream of the concatenated
parts. Read them in the following order. No entry names a filesystem path.

| Part | Contents | Maximum |
| --- | --- | ---: |
| `schema` | JSON layout used by the modules | 4 MiB |
| `map` | Engine snapshot, or the original UTF-8 input on refusal | 256 MiB |
| `profile`, `budgets` | TOML, empty when absent | 1 MiB each |
| `settings` | JSON with `record_passes`, `refused`, `map_digest` and ordered module descriptions | 4 MiB |
| `report` | JSON answer including trials and any recorded passes | 256 MiB |
| `module-0`, `module-1`, … | Exact WebAssembly bytes, rules and measurements in load order | 4 MiB each, up to 512 |

Bound the manifest to 64 KiB before LF. Bound the sum N of part sizes to
512 MiB and the compressed input to N + floor(N/100) + 1024 bytes. Require
the stream to end at exactly N expanded bytes with no extra input. Verify
every part before reading its contents. Reject unknown formats, names out
of sequence and digest mismatches. Module descriptions hold a diagnostic
`name`, optional `source` digest and `beside` settings. Never open a saved
label. Run the usual module checks and sandbox. Digests do not authenticate
the writer.

The [snapshot](engine/src/map/snapshot.rs) records supplied tables under
`rows` in live row order. Keep empty tables, missing fields, explicit nulls
and ordered forward links including repeats. Use integer nanodegrees,
integer micrometres and base units for quantities. Rebuild indexes and
reverse links. Keep `covers`, absent engine columns (`absent`), original
one-based row numbers where different (`ordinals`), `table_columns` supplied
by the loader and source ids (`sources` with kind number, prefix length in
bytes and integer flag). Retain rejected occurrences in `omitted` and
per-property `failures`, including their findings. Limit live rows to
2,000,000 and cells to 32,000,000, counting at least one per row and all
properties of its kind. A checked piece cannot stand in for its source map.

Keep the source file's `map_digest` in the report and settings. For a map
already open in memory, compute it over the snapshot. The manifest always
checks the map part as stored. Retry a refused input on replay. Compare
the whole report, preserving repeated keys and trial status, and report
the engine version separately.

## Profiles along lines

The host supplies these imports from `core`. Profiles, readings, lists, places and selectors are `i32`. Offsets and measured values are `f64` in micrometers. Shares and rates are plain `f64` ratios. Pass zero in unused numeric slots. Handles expire at the next judgement.

| Word | Answer |
| --- | --- |
| `along_open(field, left, right)` | A profile. Lists of lines, each in walking order. 0 pairs equal length fractions for a plan distance, 1 for left height minus right height, 2 for left height alone (right ignored), 3 for plan distance from each place on the left to the nearest on the whole right |
| `along_change(profile, over)` | A new profile. At each start subtract the height there from the height one effective window length further on. The stretch ends that much earlier. The two places mark the start and end of the window on the first side |
| `along_slice(profile, how, a, b)` | A new profile. 0 require the first a, 1 trim a from both ends, 2 between a and b, 3 up to a (take the whole stretch if shorter). Offsets are from the current start on the left. An excess of up to 1 µm at the end counts as the end |
| `along_read(profile, how, offset)` | A reading. 0 first minimum, 1 first maximum, 2 at offset from the current start |
| `along_stat(profile, how, value)` | 0 length-weighted mean, 1 greatest absolute rate, 2 fraction strictly below value, 3 signed rate at offset value, 4 length of the stretch |
| `along_walk(profile)` | List of readings at the ends, breaks of the profile (including nearest switches) and interior minima in order |
| `reading_length(reading, after)` | 0 value, 1 distance along the first side from its original start |
| `reading_place(reading, side)` | 0 first side, 1 second side. For a single height both give the first |
| `along_budget(steps)` | Supply the compiled rule's remaining steps as `f64` for the next open, change, read, stat or walk. Returns 0 |
| `along_steps()` | Extra steps for the last open, change, read, stat or walk as an `i32`. If it stopped for lack of steps, reports one more than the allowance |

`along_change` takes field 1 or 2 or a change of either. A gap field or a nonpositive or nonfinite window gives −1 without a reason. A window longer than the stretch by more than 1 µm gives `too_short`. Otherwise the effective window length is the smaller of `over` and the stretch length. Use it for interpolation, the profile length and both places. Positions round as ordinary floating point does, far below a micrometer. For a window whose start or end is that close to a bend, a join or the end of a measured height, the answer can be the one from either side, also for a rate or a missing height, and a slice taken before or after the change can choose differently. While both ends lie on one affine piece use its slope times the effective window length, so equal windows tie. The rate is the slope at the end less the slope at the start.

Each window needs only the values at its two ends. A summary or a slice needs those values for the windows it covers. A change of a change applies this rule recursively at both ends. A required missing height gives `missing_height` on its line.

An exact fit or an excess up to 1 µm gives one window spanning the stretch. Its profile has length zero. Minimum, maximum, mean, a spot at zero and the sole walk reading give that change. The share is 0 or 1 and either rate gives `too_short`.

[Geometry and ties](docs/wiki/Engine.md#values-along-a-line) are the same in every host. An empty, disconnected, upright or out-of-plane side and an empty or unavailable stretch give `too_short`. A spot exactly at a drawn vertex needs just that observation on that side. Interpolation and rates need both ends of their edge. A required height that nobody measured gives `missing_height` on the relevant line. A height profile that uses a broken survey, including through a temporary line, gives a gap citing its schema finding. A plan measurement can still use that line. A missing link or thing retains its own reason before the profile is made. Use `why()` after −1 or NaN as for a measurement. Invalid handles, overflow of the step count and exhaustion of storage stop the rule. A judgement may expand up to 1,000,000 input positions across profiles, keep up to 1,000,000 pieces for nearest and change profiles together and collect up to 2,000,000 readings from walks.

In addition to the ordinary word cost, charge 16 steps per input line, 128 per newly processed position, 160 per piece made by a change, 160 per piece on the first summary of a stretch and 80 per piece for a share or a walk. Building a nearest profile adds 24 per internal box visited, 96 per opposite edge examined and 80 per pair of overlapping spans compared in a merge. A cached summary and a spot have only the ordinary cost. The native host and profiler supply their remaining fuel. Modules compiled from Python and TypeScript supply their own remaining steps in either host. The engine uses the smaller allowance and checks a charge before doing the work. Running out of steps stops the rule without a reading or a missing-data reason.

## Library operations on things

`in_order` copies the complete list, preserving duplicates. It compares an optional
finite numeric reading first and breaks ties by id using `precedes`. Read each key
once in input order, even for a singleton. A NaN or infinity gives an `arithmetic`
gap about the thing that produced it. Equal ids with equal
readings retain input order. To avoid claiming a symmetric pair, compare distinct
ids with the first judged thing second and invert the answer when necessary.
For offline search the shared compiler can record `in_order` in `lox.calls`.
Hosts ignore it.

`reachable` uses ordinary reads to expand the specified neighbours. Exclude
the start and visit each thing once in increasing step count, then by id.
Propagate incomplete reads. An optional step guard gives `cannot_measure`
if a new thing is discovered beyond it. No spatial reach or primary reading
horizon is implied. Checked pieces still expand all used links to closure.
The optional `reachable` entry in `lox.calls` likewise advises offline search only.
