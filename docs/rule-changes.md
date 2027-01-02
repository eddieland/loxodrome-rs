# Changes to rules

Append one line when a stable promise changes. Use the form below. Include a
command for every edit that can be automated. Keep the old entries.

Run `lox upgrade FOLDER` to see a diff. Only `--write` edits files.
It repairs what examples expect. To bring a rule from 0.1.1 to plain checks
by hand, see [old and new side by side](rewrite-0.2.md).
It reads source without importing it. Check the drawing before applying a
change. A rule may give a reason on purpose.

On a copy of `76193ee`, this repaired all six files for `chute_ends` and
`post_near`. They built again and passed their examples. A second preview
was empty. We still had to identify the new gap in `net_tested` by hand.
See [the measurements](rule-history.md).

## What CI checks

Run `make test-frozen` to rebuild [the fixed sources](../tests/frozen).
Each language has the same twelve rules. The three maps cover complete
data, unknown fields with broken links, and a missing table. The test
compares keys with repeats, subjects, values, units, limits, severity,
positions, passes and gaps. It checks the upper end of the band against
the shared clearance and the extra positions against the map coordinates.
It also runs the Python commands on a copy.
All three sets use the same native judge. This test covers the checkout.
It cannot establish that separately packaged hosts agree.
Some examples reach experimental features. Keep them under review too.

Change the living park freely. For edits under `tests/frozen`, CI compares
the proposed tree with the target branch. Append a line below, including
the words `because` and `Update`. Explain any judgement that a command
cannot make. To check a committed change locally, run
`python3 tests/guard_frozen.py origin/main`.

## Changes

- Missing targets in complete drawings now give `schema` because validation can name the bad link. Update literal `missing_thing` in `no_verdict` or `noVerdict` with `lox upgrade FOLDER --write` after review. Add any newly required gap by hand.
- A search can no longer pass silently with undrawn neighbours because their distance is unknown. Update only rules meant to consider the drawn subset, by choosing `near_drawn` or `nearDrawn` by hand. [Old modules get the correction too](rule-stability.md#repaired-wrong-pass-in-011).
- Update hosts before rebuilding rules for 0.2.0 because 0.1.1 sets a format 4 module aside with `Rule format 4 is unsupported, rebuild for format 3.` On a kept run with such a module, 0.1.1 replay reports a different answer and exits 1. Its `explain` says `Unknown rule` and exits 0. This is no pass. If the run recorded skips, 0.1.1 refuses the kept settings and exits 2. A new host can still replay format 3.
- Rebuild every pair rule in format 4, including numeric checks. The 0.1.1 host cannot load the `near_pair` import or the `distance_limits` declaration. The new host still reads and replays format 3 rules from 0.1.1.
- A rule that returns `Result` never rounds a recorded number to whole base units because a rounded number could pass an exact limit, while a rule written for 0.1.1 keeps its rounding and its verdicts when you build it again.
- Update report readers to check for `"measured" in finding` before reading `finding["measured"]` because a decision without a number omits that key. Display `finding["reason"]` for the failed decision.
- A module of your own measurements gets other bytes when you rebuild it after a release because the release changes the version of the crates it is built from. Update the rules that call those measurements by rebuilding them too, after the measurements. Rules that call none need nothing. Modules you do not rebuild keep working together. No verdict changes.
- A native host now refuses a typed batch with a fraction in a whole number, in a quantity in base units or in a yes or no column, and one with a source id that does not fit its prefix length or its integer mark, because a kept map lost the fraction, 2.5 counted as yes, and a report on such an id stopped. Update the program that fills the batches to give whole base units, 1 or 0 for yes or no, and the right prefix length, and to mark an id that is no decimal integer as text. Maps in JSON and tables through `open_map` need nothing. See [what a native host refuses](tables.md#what-a-native-host-refuses).
- `own_crossings` now gives two crossings on one edge in walking order even where their fractions round to the same number, because it compared the rounded ones and could give the later one first. Update nothing. A rule that takes the first crossing of such a line can get the other one, right beside it, and a measurement from there can differ in its last digits. A kept run with such a line replays with a different answer.
- `place_along` now gives the last vertex up to 1 µm beyond the true length of a line, because on a line of thousands of long edges the rounded sum ended some micrometres early and the true end gave no place. Update nothing, but a rule that counts stations along such a line can count one more. `length` keeps its digits. A kept run that asked there replays with a different answer.
- `nearest_pin` now always counts an edge within its 0.32 mm cutoff, because the rounding of two distances could put the first such edge just beyond it and move the pin to a later one. Update nothing. At that cutoff a finding can show its pin on the earlier edge. No measurement or verdict changes unless a rule measures to the pin. A kept run that moves its pin replays with a different answer.
- Replay now repeats `schema.missing_target` on a row that was left out for another link to the wrong kind, because it lost that finding and reported a different answer for a run that nobody changed. Update nothing. The kept form stays the same, runs kept by 0.1.0, 0.1.1 and 0.2.0 get the finding back too, and `lox judge` answers as before.
- In the Rust library `rows::edit`, `Map::add` and the edit of a session now refuse a map from `Map::from_snapshot` that left out a row, because the kept form has no values for that row, and an edit could revive it empty, lose its finding and make a faulty map look clean. Update a program that does this to open the original map and edit that. Edits of such a map that would do no harm are refused too. A reopened map that left out no row takes edits as before. The kept form, judging, replay and the command `lox` stay the same.
- In the Rust library and the core of the page every edit of the map of an opened piece is now refused, because it lost what the piece knows about rows outside it, and a count of links could go from unknown to 0. Update a program that does this to edit the original map and cut it again. Judging in pieces and its receipts stay the same.
- After a live edit a gap now names the first missing id of its row, as a fresh judgement does and under the same key, because 0.2.0 could go on naming a later one. Update nothing unless you stored the `about` of such a gap.
- Update an import that reads the bad row from the message of `open_map` to take all of them from `Map.findings` with `recover=True`, because Arrow coordinates are now read in blocks of 8,192 rows. Of several bad rows the message names one in the first block that has any, a bad longitude before a bad latitude, where 0.2.0 searched the whole column.
- If `Map.of_rows` refuses a second map, the first one now stays open for its judges because nothing took its place, where 0.2.0 stopped them with `no map is open`. Update nothing, and a `use()` on the first map that worked around this does no harm.
- A packed map that is refused for a bad cell now names the right row, as in `shed row 2`, because 0.2.0 did not count a row of an earlier frame that was left out for a missing required link. Update nothing.
- A schema with more than 255 kinds now stops `lox check` with exit 2, because no rule could be built for it. Use fewer kinds. Update a program only if it compares the exit codes, which were 0 without rules and 1 with one in 0.2.0.
- An error about `crs` in `schema.toml` now names its own line and says what to write, as in `schema.toml:3: crs: use OGC:CRS84`, because 0.2.0 pointed a wrong name to line 1. Update a program only if it compares these texts. The exit code is the same.
- `Judge.again` and `Judge.some` now name an absent starting table in `missing_tables`, as `Judge.all` does, because in 0.2.0 their empty answer looked complete, and `some` takes ids, as in `some({"bench": ["B1"]})`, where 0.2.0 raised `TypeError`. Update a program that judges only some rows to read `missing_tables` before it reports a pass.
- A rule in Rust gets other bytes when you build it again, because Cargo now compiles all Rust rules of a folder together and the linker takes each one out. Its answers stay the same, and on the park's rules neither the steps nor the size grew, apart from 0.8% more bytes in one. Update nothing for that. Modules that you do not build again keep working, and the digest under `builds` in a report changes with the bytes, so `lox report FOLDER --report run.json` refuses a run from before the new build with `different rule builds`. Run `lox judge` again for it. A module of your own measurements in Rust changes too, in the line numbers of its panics, so build the rules that call it after it, as after a release.
- `lox check` on a folder that holds only rules in Rust or TypeScript now exits 1, because 0 looked like a pass although it checks the examples of Python rules only. Update a script that checks every folder to run `make try rule=FILE` in a checkout for these.
- In the Rust library `Session::load_tables` and `Session::try_load` now refuse the map of an opened piece of which no row arrived, and a shared copy of a piece keeps which rows got lost, because in both a count of links could be 0 where the piece cannot know it. Update a program that fills such a piece to send the lost rows and prepare the piece again. Judging in pieces and its receipts stay the same.
- In the Rust host `judging::outcome` now takes one `judging::Request` with typed fields, because `lox-rs` wrote its options as words only for the host to read them again. Update a program that passes words to fill a `Request`, which also has the fields of `Known`, or to read its words with `command::request`. `judging::command`, `with_sources` and `with_build` are now `command::judge`, and `trying::command` and `with_coverage` are now `command::try_rule`. `trying::inspect` takes one more argument and gives a `Told`, the report as data or text. `budgets_given` is in `command`. `judging::from_files`, `grants_given` and `profile_given` are gone. Commands, their output and the Python package stay the same.
- Profiles now offer `swings` because comparing adjacent readings can miss a gradual rise or fall. Update nothing in existing rules. To use it, give a positive finite length and check the pins on nearly level stretches. Only exactly equal readings tie.
- Publishing a report to Louvre now requires `mcp>=2.4.1,<3` because the HTTP stream and tool results changed in MCP 2. Run `uv pip install --upgrade "loxodrome[louvre]"` in the environment that runs `lox`. The tool and its answers stay the same.
- Height profiles now offer `change_over` (`changeOver` in TypeScript) because a fixed window can start or end between drawn places. Update nothing in existing rules. To use it, run on a host that provides `along_change` and give a positive finite length. A fall is negative.
