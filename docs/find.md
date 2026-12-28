# Find a rule before writing one

Start with the field the rule would need. To ask about a speed limit on a lane,
use `lox find FOLDER Lane.speed_limit`. In the invented park, try

```sh
lox find tests/park Pit.depth
lox find tests/park judge:Post --any search:Frame Post.carries --without measure:rope
lox find tests/park --words "water crossings"
lox find --like tests/park/rules/chute_ends.py
```

**Which rules can read the depth?** Both `chute.ends` and `chute.drops` can
follow `Chute -> into -> depth`. The latter asks `sand` in a measurement
module. An example that draws a pit or a comment about depth cannot make
a rule match this query.

## Ask by use

Give all the terms that must hold. Add one group with `--any` and repeat
`--without TERM` to exclude uses. Use class or table names.

| To find | Give |
| --- | --- |
| A kind, including inherited uses | `Swing` |
| A field anywhere, on the judged thing, or reached from it | `Swing.seats`, `direct:Swing.seats`, `via:Pit.depth` |
| A link in either direction, outwards or back | `Frame.posts`, `forward:Frame.posts`, `reverse:Frame.posts` (also `Post.carries`) |
| A drawing or a height operation | `geometry:line_maybe_z`, `height`, `height:Chute`, `height:park-bench-1` |
| A measurement, search or search target | `measure:sand`, `measure:crossings`, `search:near_if_covered`, `search:Frame` |
| A named setting, shared value or limit | `setting:min_run_mm`, `setting:passage_mm`, `limit:max_end_mm` |
| The first subject, a judged link or a possible subject of a finding | `judge:Frame`, `judge:Frame.posts`, `report:Post` |

`--unused` lists kinds, fields and links with no candidate rule.
`--only Chute` allows only map fields and links of chutes. Give individual
columns instead for a smaller set. Count selectors, reverse links and possible
drawing pins too. Either name covers a reverse traversal.

**Always** means on entry to the compiled judgement, assuming it runs.
**On a branch** means control flow can bypass the site, including early exits
for missing data. **Possible** includes computed operands and inferred routes.
Profiles like `heights` and `height_above` share a compiled call and can
match together. Several routes can fit the same compiled field. A cycle has a finite example
path. Older and Rust modules can leave the type of an extra subject uncertain.
The analysis cannot prove a path is feasible or predict a verdict. It uses
the built settings. External profiles and actual rows are outside the search.

## Ask by words or by example

`--words` ranks shared words, simple English forms and rare terms locally.
Read the matching line from the id, title, description, settings or example
name. A use filter can narrow these hits. `--like` takes a rule file with its
usual build inputs or a module. A Python draft and its TOML can sit beside
`schema.toml`. It shows up to five neighbours, weighting
compiled uses 60% and words 40%. Check the shared clues before copying.

All 36 park rules have titles. “Clearance” finds `chute.crossings`, but
“weight” misses `net.tested` and “area” misses `pit.size`. Put the question
in the **first line of the existing rule text**, for example “Was the net
tested with enough weight?” Use the Python docstring, leading TypeScript
documentation comment or Rust module comment.

## Which build?

Only use trusted sources. Like [schema-change](schema-change.md), `find`
uses one file per stem in `rules/`, preferring Wasm, then Python, Rust and
TypeScript with matching settings. It stages source builds privately. Use a
checkout for non-Python compilers. A compiled folder can instead contain
`schema.json` and the modules from `lox compile`. Keep matching measurement
modules in `measures/` or beside the rule modules. The optional
`.lox-find.json` index checks layout, measurement and rule digests.
[Time 200 compiled rules](../bench/find.py) with `python -m bench.find`.

`--json` gives `format: 1`, `rules`, `unused` and `limitations`. Each hit has
`id`, `title`, `file`, `line`, `reason`, `matches`, all `uses`, and where
applicable `score`, `excerpt` and `similarity`. A binary alone has no source
line to open (`null`) or TOML comments. Exit 0 includes no hits. Setup and
usage errors exit 2.
