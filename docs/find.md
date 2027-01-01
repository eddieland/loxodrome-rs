# Find a rule or measurement

Start with the field the rule would need. To ask about the depth of a pit,
use `lox find FOLDER Pit.depth`. In the invented park, try

```sh
lox find tests/notices Notice.words text:contains
lox find tests/park Pit.depth
lox find tests/park judge:Post --any search:Frame Post.carries --without measure:rope
lox find tests/park --words "water crossings"
lox find --like tests/park/rules/chute_ends.py
```

**Which rules can read the depth?** Both `chute.ends` and `chute.drops` can
follow `Chute -> into -> depth`. The latter asks `sand` in a measurement
module. An example that draws a pit or a comment about depth cannot make
a rule match this query.

## Find a measurement

Try `lox find tests/park --words crosses itself`. Even with an empty
`rules/`, the measurements show `own_crossings(one: Thing) -> list[Place]`.
Use it on a line or the border of an area. Use `crossings` for two.
See [which Python word to use](python/write.md#find-a-measurement).

Try a name or a short phrase such as “self intersection”, “how far”
or “area of a polygon”. The search uses a small set of synonyms and
can match a description’s first sentence, such as “Every drawn position”.
Read the line under each match. For “How far along the line is this point?”
use `length_before`. For the shortest distance from the point to the line
use `distance_to`. For a pin when two places are equally near, try
`lox find tests/park --words pin at equal distances`. The park's
[`post.near`](../tests/park/rules/post_near.py) uses `nearest_pin` for display.

For a text field or a choice, try `lox find tests/notices --words substring`,
`--words prefix` or `--words suffix`. The catalogue shows `part in text`,
`text.startswith(part)` and `text.endswith(part)` even before you write
a rule. A single `text:starts_with` shows the prefix test and any rules
that use it.

With `[quantity.Angle]`, try `lox find FOLDER --words signed turn at each corner`
for `turns(line)` or `lox find FOLDER --words angle between two directions`
for `angle_between(before, after)`. Both give [angles](geometry.md#turns-at-corners)
in degrees or millidegrees. For a single vertex of a line,
`vertex_turn_deg(line, spot)` gives a number in degrees even without the table.

Use `lox find FOLDER --measurements` to browse what this schema can use.
A folder with points alone has no line width.
For [optional drawings](geometry.md#optional-drawings), “has a drawing”
finds `is_drawn`. “Only surveyed neighbours” finds `near_drawn`. Keep
`near` if an undrawn neighbour could change the answer.
“Count the posts” finds `how_many`. “Temperature of the sand” finds no
measurement, even though the park has one for sand depth.

A single `measure:NAME` also shows the matching declaration alongside
rules with that compiled use. Other use filters narrow the rules.
The measurements come from the engine, the Python rule library and the
schema, including custom declarations built in `measures/`. A declaration
can be found before its module is built. Import custom words from
`kinds.py` and supply the matching module to run them.

Each result gives the Python signature, meaning, result unit, kinds in
this schema and an example rule when the call can be identified. The
compiler records which library calls it resolved. For `knows`, it also
records the properties tested. A rule that tests a drawing cannot serve
as an example of `knows` on a value or link. With an older module
that lacks this information, a generated measurement can still have an
example if the rule calls its import directly.

## Ask by use

Give all the terms that must hold. Add one group with `--any` and repeat
`--without TERM` to exclude uses. Use class or table names.

| To find | Give |
| --- | --- |
| A kind, including inherited uses | `Swing` |
| A field anywhere, on the judged thing, or reached from it | `Swing.seats`, `direct:Swing.seats`, `via:Pit.depth` |
| A link in either direction, outwards or back | `Frame.posts`, `forward:Frame.posts`, `reverse:Frame.posts` (also `Post.carries`) |
| A use of any required forward link or a particular one, including a reverse traversal | `required:link`, `required:Walk.kerb` |
| A drawing or a height operation | `geometry:line_maybe_z`, `height`, `height:Chute`, `height:park-bench-1` |
| An angle setting or bearing calculation | `angle`, `angle:max_bend_deg`, `angle:turn_deg` |
| A measurement, search or search target | `measure:sand`, `measure:crossings`, `search:near_if_covered`, `search:Frame` |
| A compiled substring, prefix or suffix test | `text:contains`, `text:starts_with`, `text:ends_with` |
| A named setting, shared value or limit | `setting:min_run_mm`, `setting:passage_mm`, `limit:max_end_mm` |
| The first subject, a judged link or a possible subject of a finding | `judge:Frame`, `judge:Frame.posts`, `report:Post` |

`lox find tests/park required:Walk.kerb` finds `walk.pace` by the link
declaration and compiled use. A read minimum alone does not match.
Rules that never use the link can still get a gap on a rejected row.

`--unused` lists kinds, fields and links with no candidate rule.
`--only Chute` allows only map fields and links of chutes. Give individual
columns instead for a smaller set. Count selectors, reverse links and possible
drawing pins too. Either name covers a reverse traversal.

**Always** means on entry to the compiled judgement, assuming it runs.
**On a branch** means control flow can bypass the site, including early exits
for missing data. **Possible** includes computed operands and inferred routes.
Several routes can fit one field. The table gives a sample path for cycles.
Profiles like `heights` and `height_above` share a call and can match together.
The `angle` query uses declared Angle settings and compiled calls to
`direction_deg`, `line_direction_deg`, `vertex_turn_deg` or `turn_deg`.
For example, `lox find tests/park measure:turns` looks for
`vertex_turn_deg` or the earlier walk with directions and turns.
This and `measure:angle_between` are possible
matches because hand-written code can call the same engine words.
For a catalogue example of either helper, the compiler must have recorded
the call to the generated function in `kinds`.
Older and Rust modules can leave the type of an extra subject uncertain.
The analysis uses built settings. It cannot prove a route feasible, apply
external profiles or predict a verdict.

## Ask by words or by example

For rules, `--words` takes one argument. Quote a phrase to rank rules by
all its words. In `lox find tests/park --words water Pit.depth`, only rules
that can read `Pit.depth` qualify. The measurement search can also read
an unquoted phrase such as `--words crosses itself`.

A rule can match any word or simple English form. Rare words and titles
count more. Check the matching line from the id, title, description,
settings or example name.

`--like` takes a module or rule with its usual build inputs. A Python draft
and its TOML can sit beside `schema.toml`. It shows up to five neighbours,
weighting compiled uses 60% and words 40%.

All park rules have titles. “Clearance” finds `chute.crossings`, but
“weight” misses `net.tested` and “area” misses `pit.size`. Put the question
in the **first line of the existing rule text**, for example “Was the net
tested with enough weight?” Use the Python docstring, leading TypeScript
documentation comment or Rust module comment.

## Which build?

Use trusted sources. Like [schema-change](schema-change.md), `find` takes one
file per stem in `rules/`, preferring Wasm, then Python, Rust and TypeScript
with matching settings. It builds sources privately on each run. Build tools
run offline. Use a prepared checkout for non-Python compilers.

For compiled rules, supply `schema.toml` or the `schema.json` and modules
from `lox compile`. Keep matching measurement modules in `measures/` or
beside the rules. Compiled helpers need no source. This check cannot certify
a build for judging. The optional `.lox-find.json` index checks layout,
measurement and rule digests.
[Time 200 compiled rules](../bench/find.py) with `python -m bench.find`.

`--json` gives `format: 1`, `rules`, `measurements`, `unused` and `limitations`.
If a file in `rules/` was not searched, `left_out` has its name in `files` and the reason in `why`,
and the text ends with a warning. See [what is left out](explain.md#left-out).
Where a source and its module lie side by side, the module is searched. It answers for the source in
Python with the same name, unless `find` can read the id in that source and it is another one. If it
cannot read the id, a warning names the source, and `unread_ids` has the same `files` and `why`.
This cannot tell whether the module is older.
A file in `rules/` that nobody can read stops the search with exit 2.
Each measurement has `name`, `signature`, `about`, `unit`, `kinds`, `source`
and a rule id in `rule` (or `null`). Each rule hit has
`id`, `title`, `file`, `line`, `reason`, `matches`, all `uses`, and where
applicable `score`, `excerpt` and `similarity`. A binary alone has no source
line to open (`null`) or TOML comments. Exit 0 includes no hits. Setup and
usage errors exit 2. An empty search names its scope and suggests the
next command. “No rules to search” means the folder had no candidates.
Check the path before starting a new rule. A draft given to `--like`
is excluded from its own results.

Try `lox find tests/park --words incoming` for reverse links in row order,
including repeats. The catalogue shows `incoming` on kinds with a reverse list.
Try `lox find tests/park --words "first by id"`, `--words connected`, `--words "breadth first"` or
`--words downstream`. These queries also find the helpers before you write a rule.
The Python and TypeScript compilers record uses in `lox.calls` for
`in_order` and `reachable`, including in called helpers. Search adds
the corresponding vocabulary even when the rule title omits it.
For Rust and older builds search uses the wording in the rule and examples.
It also recognises `reachable` in a rule description. The search result explains
that the helper visits connected things breadth first and excludes the start.
A word match is a lead. Check the direction with a link query and the code.
