# Send an inspection as one file

Run the installed command in a trusted folder with `schema.toml` and `rules/`, or name the folder after `report`.

```sh
lox report --map map.json --profile local.toml --out inspection.html
lox report --map map.json --record-passes --time "27 Dec 2026, 20:42 UTC"
```

Only the map is required. The default is `report.html` with no date. As with `lox judge`, Ruff can format Python rules. Other languages can supply `rules/*.wasm`. Neither Node nor a connection is needed.
To [publish a copy to Louvre](louvre.md), install `loxodrome[louvre]` and add `--to louvre`. The file stays on disk.

![The invented park filtered to post.near, largest difference first](report-park.webp)

Open the HTML in a recent browser with JavaScript enabled. Press `/` to find an ID. Sort within a rule and step with ↑ and ↓. **Map** keeps your filters and selection. Pick a cluster, then a row to zoom in. **Print** ignores filters. Choose portrait A4 or Letter at 100% with browser headers and footers off.

When a tap reaches several marks, the nearest centre wins. If that mark is a witness, a pin or cluster less than one pixel from the witness, centre to centre, takes precedence.

Check **Run details** for missing tables, counts, builds and files that were [left out](explain.md#left-out). With such a file the page says Incomplete. A [gap](results.md) has no verdict. Exit 4 means findings, 1 a stopped rule and 3 a refused map. Each writes a file. A rule that cannot be read or built is stopped, as in `lox judge`. Review IDs, diagnostics and locations before sharing.

A pin on a line made by a rule has a dashed path labelled “Constructed line”.
A finding with no pin or a gap for a missing drawing can also show this
path for a named place on the line.
If several qualify, the first by label supplies the path. Its positions share
the drawing allowance. Omit an entire path if it will not fit. Pins and
named places stay. Only map subjects have ids. Older modules that
built lines with `line_add` keep just the pin, including on replay.

## Use a saved run

With a [kept run](keep.md), use `lox report run.lox`. It judges again from the file, checks the report and writes the page. For a JSON report, keep the other inputs alongside it.

```sh
lox judge --map map.json --json --record-passes > run.json
lox report --report run.json
```

Use the original folder and profile. The command rechecks builds and results using the adjacent `map.json` or an explicit `--map`. Older runs without `map_digest` cannot distinguish maps with identical results.

## Large runs

The file keeps all counts, errors, schema findings and stops. Other findings, gaps and passes each share 1,500 places across rules, at least one per rule. Trials have separate allowances. Search covers included rows. Drawings share 300,000 vertices. Print takes up to 1,500 rule findings and 1,500 schema findings per section. The header states omissions.

For invented two-point swings, 3, 800 and 100,000 errors took 78 KB, 362 KB and 2.76 MB. With 100,000 warnings the file took 650 KB and omitted 98,500 rows. Complex inputs can exceed 5 MB.
