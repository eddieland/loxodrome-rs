# Check a JSON map against a pack

Run this from the checkout root. Use `uv run --locked lox` in place
of `lox` if you work from source.

```sh
lox json-schema tests/park > park.schema.json
```

This describes the maps that you write, for editors and validators.
`lox layout` prints the numbered kinds and properties that the engine opens.

The command reads only [schema.toml](../tests/park/schema.toml). It needs
no built measurements and imports no rules. Regenerate the file after
changing the TOML. Use `lox --text json-schema tests/park` if your
environment sets `LOX_OUTPUT=json` and you want the file without CLI metadata.

The root of the Draft 2020-12 document checks a [map snapshot](geometry.md#a-map).
Each entry in `$defs` checks one row. The keys are the table names in
the data. For example, `$defs.net` includes the fields inherited from
`Frame`. There is no `frame` table. A post has no input field for the
reverse link `carries`.

## Get suggestions in an editor

In VS Code, put this association in the workspace's
`.vscode/settings.json`. Keep the generated file at the checkout root.

```json
{
  "json.schemas": [
    {
      "fileMatch": ["/tests/park/*.json"],
      "url": "./park.schema.json"
    }
  ]
}
```

Open [single.json](../tests/park/single.json) and request completions
for the slide's `age_group` value. The editor offers `"toddlers"`,
`"all"` and `null`. Keep the association in the editor settings.
Adding `$schema` to the map itself would introduce an unknown table.

## Validate a file and a row in Python

Install `jsonschema` with `python -m pip install 'jsonschema>=4.18'`.
Run this from the same folder. Each `validate` call raises
`ValidationError` on the first mismatch.

```python
import json
from pathlib import Path

from jsonschema import Draft202012Validator

schema = json.loads(Path("park.schema.json").read_text())
park = json.loads(Path("tests/park/single.json").read_text())
Draft202012Validator.check_schema(schema)
Draft202012Validator(schema).validate(park)
Draft202012Validator(schema["$defs"]["slide"]).validate(park["slide"][0])
```

Rust hosts can call `Layout::json_schema()` after `loxodrome_schema::read`.
Without Python, use [`lox-rs json-schema tests/park`](rust-command.md) or
`lox-schema json-schema tests/park/schema.toml`.

## What a pass means

A map that loads without [schema findings](bad-rows.md) must pass,
as must each of its rows. Compare the decoded values. The loader
reads JSON decimals as doubles, so it can accept `2000.0` as a whole
number and cannot recover digits lost in conversion. The schema says
`"multipleOf": 1` and not `"integer"`, because VS Code marks `2000.0` as
no integer.
The engine can recover from bad input, so opening a map successfully
is only the first step. Check the findings too.

* Supply `"crs": "OGC:CRS84"`. Omit an unknown table. Give `[]` for
  a known empty one. Only edits can withdraw a table with `null`.
* A row needs an id and the fields declared `required`. A missing
  ordinary value is unknown. The loader also takes `null` for
  non-required fields. With `may_be_none`, it means explicitly none.
* A link can be a text id or an array of ids. A single link takes at
  most one entry. A required link needs at least one id. On a list,
  `null` means empty, repeats count and `at_least` applies on a read.
* The field description gives the display unit of a quantity. The whole
  map needs a compatible unit for each non-null reading, as in
  [chutes.json](../tests/park/chutes.json). Unused unit declarations
  can go unchecked. Only a quantity has a unit. Both the loader and the
  schema refuse one on text or a link, and one on a number or a yes or no
  that has a value. The engine scales and rounds quantities before
  checking the [numeric limits](../contract.md#whole-numbers-on-input).
* A point is a longitude and latitude pair in integer nanodegrees.
  A line has at least two positions. A polygon has one `shell` of at
  least three. Surveyed lines use triples with a whole height in the
  declared survey unit. Only `line_maybe_z` accepts a null third slot.

The engine checks for repeated ids across tables and checks the kind
and existence of link targets subject to [coverage](coverage.md).
It checks that a line has two distinct plan positions and that each
drawing stays within 20 km of its first position. The upright chute
in [results.json](../tests/park/results.json) passes the schema but
gives a geometry finding because only its height changes. The engine
also checks coverage outlines for crossings and their 600 km extent.

The loader refuses a name that comes twice in one JSON object. Python and
Ajv validate what is left after decoding, where the last one wins, so
`{"crs":"OGC:CRS84","post":null,"post":[]}` passes there.
