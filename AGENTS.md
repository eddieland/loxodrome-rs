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
| Understand a map and its verdicts | [lox-understand](loxodrome/src/loxodrome/skills/lox-understand/SKILL.md) |
| Find, write and test a rule | [lox-write](loxodrome/src/loxodrome/skills/lox-write/SKILL.md) |
| Port a check and review every difference | [lox-port](loxodrome/src/loxodrome/skills/lox-port/SKILL.md) |
| Judge a map, inspect results or compare runs | [lox-run](loxodrome/src/loxodrome/skills/lox-run/SKILL.md) |
| Trace a surprising result or stop | [lox-debug](loxodrome/src/loxodrome/skills/lox-debug/SKILL.md) |
| Measure and speed up a correct rule | [lox-profile](loxodrome/src/loxodrome/skills/lox-profile/SKILL.md) |

Give maps and edits `"crs":"OGC:CRS84"`. Use integer nanodegrees,
longitude first. Supply units for quantities. Give `[]` for a known
empty table. Check schema changes before replacing the old layout.
Rebuild the schema and modules together.

With the wheel, [install the skills](docs/skills.md) in your own project.
In this checkout they are already linked. Use `uv run --locked lox`
from the root for Python. For park examples, language differences,
Rust, TypeScript and custom measurements see [RULES.md](RULES.md).
