# Work on a rule

For changes to the engine, libraries or tools read [CONTRIBUTING.md](CONTRIBUTING.md).

Run source commands only on trusted code. They import the rules and
Ruff can edit them. Search for an existing rule first. Before adding a
measurement, try `lox find . --words crosses itself` with your own question.
See [Find a measurement](docs/python/write.md#find-a-measurement).

Write a new Python rule as [plain checks](docs/plain-checks.md). To rewrite
one from 0.1.1 that returns `Measured`, follow
[old and new side by side](docs/rewrite-0.2.md).

Agree what the rule should say before writing it. For Python, put literal
settings on the decorator. Use TOML for shared numbers, shared rules or
independent review. Work out examples by hand. An unknown value stays
unknown. A gap never proves a pass.
Pass the thing to plan measurements even with an optional drawing.
Use `is_drawn(thing)` only when the rule has another source of evidence.
For [nearly tied places](docs/nearest.md), measure to the drawing.
Use `nearest_pin` only to choose where to point.

Read [the command guide](docs/command.md) for output selection and exits.
Use `lox --json COMMAND` for a complete result with CLI metadata. Automatic harness output can be paged.
Read `cli.problems` and `cli.next`, and check `unmeasured` on judge.
The old local `--json` on judge still writes the portable report.
Use [shadow](docs/results.md#try-a-candidate-folder) for two rule folders
on one map. Check `incomplete` and both reports even on exit 0.

## Where to start

With a source archive, install uv and rustup. Run `uv sync --locked`
beside `uv.lock` once. The first Rust build can take several minutes.
Use `uv run --locked lox` wherever a skill says `lox` inside the archive.
With an installed wheel, use `lox` directly.

- **New project.** Make a folder such as `park/` with `schema.toml`
  and `rules/` inside. Work there. Use `from kinds import Bin` as in the
  [complete example](skills/lox-write/references/bin.md).
  From the root, `uv run --locked --directory park lox check .`
  runs inside `park/` with the same imports.
- **Existing package.** Start where its imports begin. For
  `from example.playground.kinds import Swing`, stay at the archive root.
  Use `example/playground` in place of `.` and prefix the paths too.
  Try `uv run --locked lox try example/playground/rules/swing_room.py`.

Choose the page for the task. Open its references only as needed.

| Task | Skill |
| --- | --- |
| Understand a map and its verdicts | [lox-understand](skills/lox-understand/SKILL.md) |
| Find, write and test a rule | [lox-write](skills/lox-write/SKILL.md) |
| Port a check and review every difference | [lox-port](skills/lox-port/SKILL.md) |
| Judge a map, inspect results or compare runs | [lox-run](skills/lox-run/SKILL.md) |
| Trace a surprising result or stop | [lox-debug](skills/lox-debug/SKILL.md) |
| Measure and speed up a correct rule | [lox-profile](skills/lox-profile/SKILL.md) |

For [JSON map input](docs/json-schema.md), `lox json-schema FOLDER` prints
a schema for editors. Check loader findings for links, repeated ids and
geometry extent.

Give maps and edits `"crs":"OGC:CRS84"`. Use integer nanodegrees,
longitude first. A whole number can have a decimal point. In a survey
with unit `mm`, `2000.0` is valid. For fractions, choose a finer unit
or round before import. Supply units for quantities. Give `[]` for a known
empty table. Check schema changes before replacing the old layout.
Omit an unsurveyed optional drawing or give `null`. An empty shape is
invalid. If a rule needs the missing drawing, give a gap.
Rebuild the schema and modules together.
Use `required = true` on forward links when a missing or empty list
invalidates the row. See [the first kerb](RULES.md#links-and-searches).
Use `fails("P", 1)` for a finding without a pin only when no kind in
the key declares geometry. A missing optional drawing gives a gap when
the default pin needs it. Use `.at(spot)` to pin the finding elsewhere.
A witness from `.show(...)` stays on either answer.

When comparing a port with [`lox fuzz`](docs/fuzz.md), check the completed
map count, schema refusals and any unreached exceptions. Leave out `--cases` to let fuzz
include later exception cases. An incomplete search proves no pass.
For [drawing targets](docs/fuzz.md#how-a-comparison-becomes-a-drawing), rebuild both versions.
Keep Rust source beside its settings. Check the five probes per number in the report.

The skills are linked in this checkout. For other projects see
[how to install them](docs/skills.md).

For [free text](RULES.md#text-on-notices), try `"SLOW" in notice.words`. Check case, empty and missing text separately.

For [units in plain checks](docs/units.md), compare a length with
`Length.zero()`. Use `slope(fall, run)` for a grade limit. Dividing one
length by another gives a plain number and a zero divisor leaves a gap.

For [bends](docs/geometry.md#turns-at-corners), try `lox find FOLDER --words signed turn at each corner`.
Use `lox find FOLDER angle` to find rules that measure angles.
Use `[quantity.Angle]` in the schema and `turns(line)` from `kinds`.

When porting a check, compare [link counts and order](docs/geometry.md#what-a-reverse-list-holds).
A reverse property lists each source once in map ID order. `incoming`
keeps repeats and follows the supplied rows within each source table.

Use `line_through` for a path through existing places in a Python rule.
It checks the whole path. Check individual sides when each must have extent.
See [the two joins and a middle pin](docs/python/write.md#join-places).

For park examples, language differences, Rust, TypeScript, custom
measurements and large nightly runs see [RULES.md](RULES.md).

For [one check per nearby pair](docs/plain-checks.md#judge-a-pair), use
`each=pairs(Post, within=m(2))` with two post parameters. Give two kinds
in argument order for a post and a slide. Choose `within` to cover the pairs
you want to judge. Use ordinary `near` to count all neighbours of a post.

For a stable list use `in_order(walk.beside)`. Check repeats, ties and missing targets.
For connected things use `reachable(one, lambda w: w.beside)`. Test cycles and missing branches.
