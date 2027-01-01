# Why did this rule say that?

Copy one key from a finding, gap or recorded pass. Use the **same map, rules and profile**.
With the wheel or in a checkout, the arguments after the key work as for `lox judge`.
For a [kept run](keep.md), use `lox explain KEY run.lox` on its own. It uses the saved map, profile and compiled modules.

```sh
lox explain 'post.room/P@C' tests/park --map tests/park/results.json --profile tests/park/room.toml
lox explain 'post.near/L/R' tests/park --map tests/park/results.json --json --html gap.html
make explain key='chute.crossings/C@B#0:20000:0' rule=tests/park/rules/chute_crossings.rs map=tests/park/say-more.json
make explain key=post.strip/P use=tests/park map=tests/park/strip.json html=strip.html
```

In the first example, find P and the nearest point on slide C. Check the marked line
against the scale. The rule rounds 1658.614 mm to 1659 mm. The busy-day profile asks for
1800 mm, so the rounded separation needs another 141 mm. Moving a vertex can also move
the nearest point, change the neighbours or remove the comparison. Survey and judge again.

For `distance_to`, the dashed segment joins a place to the closest point on a drawing,
or the closest points on two drawings. A dot marks zero distance, including a crossing
or a place inside an area. With `border_distance` the segment ends on the outline even
from inside. The label gives the distance the rule received. If putting the endpoints
on the map grid changes the count in the rule's unit, the measurement also tells you
how far apart the drawn points are.

In the second example, nobody recorded L's age group. At 332 mm, the 200 mm toddler
limit fails and the 500 mm default passes. Check slide row 4. Enter only what you know.
An omitted value is unknown. Explicit `null` means none where the schema allows it.

## Running it

- The folder defaults to `.`. Without `--map`, the same data file is chosen as by `judge`.
  Source commands import trusted code. Use `--rule rules/name.py` to select a particular file,
  even if others in `rules/` share its id. The answer does not name those that load.
  In a checkout use `make explain` for Rust or TypeScript, with `rule=…rs` or `rule=…ts`.
  With `use=FOLDER` the first language per stem wins as for `make judge`. Add `profile=FILE`,
  `json=1` or `html=FILE`. The wheel can also take `--rule FILE.wasm` from any language.
  Ship its matching schema, measurement modules and settings beside the module as for the native judge.
  For a stripped module, rerun from source as above to get the answer line.
- Add `--report run.json` (or `report=run.json`) to compare the saved [build](results.md#which-build-ran)
  with this one. From source, the command builds an ordinary module too if it needs to compare bytes.
  A `warning` names the differences or tells you there is no recorded build.
- <a id="left-out"></a>A pass stands alone only if every file in `rules/` was looked at. The command
  lists the folder once and stops with exit 2 if it cannot. `judge`, `explain`, `find` and `report`
  then name each source and compiled module beside their answer, unless it is

  - the file that the answer comes from, which is `file` in the JSON,
  - the source or the compiled module of that file. That is one with the same name, unless its id can
    be read and is another one. `explain` also names one whose id it cannot read,
  - a module of measurements, or
  - with `explain` a file that loads and holds another rule.

  The warning gives a reason for each: its id if it has one, such as an old module with the id of the
  rule that was judged, `not compiled`, `not loaded`, `no id` or `cannot be read`. What nobody can read
  is always named. `make explain` builds Rust and TypeScript, but beside a `rule=FILE` it does not
  build the others. Standard error has the reason why a rule in Python does not load.
- **In a script** do not take exit 0 for a pass. If no rule in `rules/` could be looked at, the
  exit code is 0 with the status `unknown_rule`. Up to 0.2.0 it was 2. Read `status` in the
  JSON, and accept a `pass` only if there is no `left_out`.
- Each invocation builds in its own temporary directory and removes it even on an error.
  Two people can explain keys from the same read-only rules. In a checkout, install the CLI first
  with `uv sync --locked`. Keep the temporary directory and any requested HTML output writable.
- Keep the complete `@partner` and `#station`. Inside ids use `%25`, `%2F`, `%40`, `%23`
  for `%`, `/`, `@`, `#`. An unrelated occurrence of a crossing is a different key.
- The selected rule runs through its examples and the map. A later stop discards earlier answers.
  Only the selected call is watched. The engine records executed reads, including branch tests.
  It separates partner callbacks, restricts searches to the relevant results and drops redundant
  selector alternatives. This records dependencies observed on that path. It cannot prove which
  individual edits to arbitrary rule code or geometry would keep the path unchanged.
- Text goes to stdout. `--html FILE` adds a self-contained page with the comparison beside the plan.
  Use the north arrow and scale bar for horizontal distances. A dashed segment shows a recorded
  plan distance. Heights are given in words. A default pin is just the first position.
  Exit 0 includes explained findings and absences, 1 a stopped rule, 2 bad setup, 3 a refused map.

## JSON, format 1

`--json` replaces the text. Fields without evidence can be absent or null.
A location has `file` and one-based `line`. A point has `lon_ndeg`, `lat_ndeg`, optionally
`id` and `xy_um` (east, north in micrometres from `origin`). See [reports](../contract.md#reports)
for the ordinary `finding`, `gap` and schema `problem` objects embedded unchanged where available.

- The envelope has `format`, `key`, `map`, `profile`, `status` and, for a loaded rule,
  `rule` (id), `text`, `version`, `link` and `trial`. `occurrences` preserves repeated links in order.
  `file` is the source or module that was explained. `left_out` has the `files` that this answer says
  nothing about and `why` they matter, if there are any.
  Top-level status follows the first occurrence. Check each occurrence's own `status`.
- A verdict is `pass` or `finding`. `gap` means no verdict. `schema` identifies a schema finding.
  `refused` has a fatal `problem`, `stopped` has `why`. `unknown_rule` means no module matched,
  `unknown_id` lists missing row ids in `unknown`, `not_judged` means no matching job,
  `no_comparison` means no such comparison on that call and `off` means disabled by settings.
- On a stop, the host replays just the failed call. `stop.rows` gives the actual inputs, which
  may belong to an `example` or a later row. Read `stop.stack` from the rule to the innermost
  helper (`name`, `file`, `line`). Rust can inline calls. Check `help` for missing frames.
  An engine read or arithmetic error that gives a gap can carry the same path in `code.stack`.
- Each occurrence gives `subjects`, `origin`, accepted `things` (`kind`, one-based `row`, `id`,
  `shape`, `points`), optional survey `window`, pin `at`, whether `explicit`, other `shown` points
  by label and `code` where the answer was formed. When that line is missing, `source_help` tells
  how to rerun from source. A rejected shape never substitutes for a reading.
- `readings` gives each limit `name`, `unit` (empty for a whole number), `measured` when
  known, optional `code` and `sense`. Rules with a full reading give
  `comparison` per reading. Exact readings keep their fractions. Passing comparisons are `at_most` ≤, `below` <, `at_least` ≥,
  `above` >, or `band` ≤ the low edge **or** ≥ the high edge. The first reading may have a
  `bound` with `direction` (lower or upper), `reason` and `about` on the occurrence.
- `ends` lists each judged `id` and possible `cases`. `when` maps selectors to values, outermost
  first, with [] for the default. Each case has applicable `limits` in reading order, or `off`.
  `switch` is the winning off setting, including false for enabled. `result` is local to a case
  or limit. Both active ends must pass. An unknown selector can leave several possible results.
- Each limit or switch has `name`, `value`, optional `upper` (another limit), `exception`
  (one-based after expanding `any`), `where` (matching values) and `source` (location,
  `layer` of schema, rule or profile, optional `shared` name and `why`).
- `reads` gives `op`, optional `id`, `other`, `property`, `index`, `known`, `value` or selector
  `values`, `unit`, `code` and setting `source`. Places use `at`, `to`, `point`. Searches use
  `tables`, `within_mm` and `selected` for a subset. Profiles can give `field` on the profile and its readings,
  `right`, `how`, `offset_mm` and `after` (distance along). A `constructed: true` read refers to
  a line made by the rule. Turns give `before` and `after` in degrees.
- For a pin on a line built with `line_extend`, `constructed` on the answer
  gives the route. With `no_place`, the first named place on such a line
  in label order supplies the route. The plan draws it dashed and shows
  the named place as a dot without adding a pin. A batched `line_extend`
  shows each input separately. Older `line_add` calls keep the pin alone.
  For `own_crossings`, `crossings`, `line_length`, `line_nearest`, `nearest_pin` and `place_along`,
  `points` records a constructed first line. A constructed second line in
  `crossings` gives `other_points`.
  In the strip example the dashed far join crosses the right side at the pin.
- For `place_distance`, `distance_to_thing`, `thing_distance` and `border_distance`,
  `value` is the unrounded distance in millimetres. The closest points are `at` and `to`,
  in the order `id` to `other` (place to outline for a border). They coincide at zero.
  Only a different rounded count adds `drawn_mm`, the distance between the grid points.
- `changes` are independent reversals tested with the same comparison, nearest first per reading.
  Each gives `name`, signed `delta`, `to`, `unit`. `together` requires complete readings and all
  listed changes. With a bound its delta is relative to the bound. The true change is unknown.
  A null `map_edit` means only the reading was tested. Check `reads` for the inputs. A count
  of 100 links cannot tell you which links to change.
- A gap's `missing` can locate a `table`, `kind`, `row`, `id`, `property`, height `sample`, `at` or
  `within_mm`. `problem` gives the schema finding. For one missing flag or up to four choices,
  `alternatives` gives the `value`, resulting `status` and possible `reason` or `why` after
  judging a copy with that field supplied. The original map stays untouched.

## Cost of an ordinary run

Only `explain` installs the observer. I timed 100,000 passing pits from `bench.passes` without
pass recording, alternating release builds of `54b61a0` and this change on one CPU. Each of six
batches dropped four warmups and kept 21 pairs. The test build ran alongside, so times varied.
Median CPU milliseconds ± median absolute deviation went from 242 ± 16 to 241 ± 16 in Python
on an open map, and from 266 ± 28 to 269 ± 28 in the native judge with the same compiled rule
and JSON each time. These measurements cannot resolve a small slowdown.
