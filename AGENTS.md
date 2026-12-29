# Work on a rule

For changes to the engine, libraries or tools read [CONTRIBUTING.md](CONTRIBUTING.md).

Start in the folder with `schema.toml`. Run source commands only on
trusted code. They import the rules and Ruff can edit them. Search for
an existing rule first. Agree what the rule should say before writing
it. Keep limits in settings. Work out examples by hand. An unknown
value stays unknown. A gap never proves a pass.

Choose the page for the task. Open its references only as needed.

| Task | Skill |
| --- | --- |
| Understand a map and its verdicts | [lox-understand](skills/lox-understand/SKILL.md) |
| Find, write and test a rule | [lox-write](skills/lox-write/SKILL.md) |
| Port a check and review every difference | [lox-port](skills/lox-port/SKILL.md) |
| Judge a map, inspect results or compare runs | [lox-run](skills/lox-run/SKILL.md) |
| Trace a surprising result or stop | [lox-debug](skills/lox-debug/SKILL.md) |
| Measure and speed up a correct rule | [lox-profile](skills/lox-profile/SKILL.md) |

For a trusted local edit, [watch the deciding lines](docs/live.md) with `lox watch RULE --page`.
Keep its private address and evidence to yourself.
For a changed verdict, [record the same key on both revisions](docs/first-difference.md).
Keep the two recordings private. Check the deciding lines before changing a rule.

Give maps and edits `"crs":"OGC:CRS84"`. Use integer nanodegrees,
longitude first. Supply units for quantities. Give `[]` for a known
empty table. Check schema changes before replacing the old layout.
Rebuild the schema and modules together.

The skills are linked in this checkout. For other projects see
[how to install them](docs/skills.md).

Use `uv run --locked lox` from the root for Python. For park examples,
language differences, Rust, TypeScript, custom measurements and large
nightly runs see [RULES.md](RULES.md).
