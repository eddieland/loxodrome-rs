# Repeat a judgement from one file

Keep the run while you still have the inputs. In a trusted rule folder, add
`--keep` to the usual command. Include [passing keys](results.md) if you
will need to check that a particular comparison passed.

```sh
lox judge . --map map.json --record-passes --keep run.lox
```

The output and exit status are the usual ones, even for findings or a
refused map. Copy just `run.lox` to another machine with the base package.
From an empty directory there, try these commands. Substitute a key from
your own run in the last one.

```sh
lox replay run.lox
lox report run.lox --out inspection.html
lox explain 'post.clear/P:7' run.lox --html post.html
```

## Check the replay

Replay judges again. Its one line says whether the full report agrees,
which keys or report fields differ, and whether the engine version changed.
Exit 0 means the answers agree, even for the same refusal. Exit 1 means
they differ. Exit 2 means replay could not run. A different engine version
alone leaves the answer unchanged.

The releases 0.1.0, 0.1.1 and 0.2.0 all wrote engine `0.0.1` into a kept run.
A later engine replays such a run and adds `Different engine (saved 0.0.1, now …)`.
That field cannot say which of the three kept it. The rules in the file can tell
0.2.0 from the others: it builds them in format 4, and 0.1.0 and 0.1.1 in format 3.

[Report](report-file.md) checks the answer before writing the offline page.
[Explain](explain.md) traces the selected comparison with the saved modules.
Source files and their line listings are unnecessary. Both commands also
accept `--report run.lox`. The saved profile and pass setting travel with the run.

To [publish the inspection](louvre.md), try `lox report run.lox --to louvre --dry-run`
first. Remove `--dry-run` to send the page. The archive stays local. Any
omissions to fit the page leave the kept report and offline HTML unchanged.

## Packed maps and workers

```sh
lox judge . --map map.lox --packed --jobs 4 --keep run.lox
lox replay run.lox --jobs 2
```

Use `--packed` when judging a [LOXROW1 map](tables.md#packed-snapshots-for-the-native-judge).
The archive stores the usual snapshot and the digest of the original packed
bytes. Replay needs only the archive. Choose `--jobs N` or `--jobs auto`
independently on either command. One worker is the default.

Format 1 limits the uncompressed snapshot and report to 256 MiB each and
the map to two million live rows and 32 million cells. Only refused JSON
input can be kept verbatim. Capture and replay need the complete report
in memory and refuse `--spill`. For larger runs use
[the nightly command](large-maps.md) and retain the inputs separately.

## From an open map

With `park` and `points` from [Two posts](tables.md#two-posts), keep the
judgement before closing the map. The same call works after edits, with
`recover=True`, or on a map opened from rows.

```python
from contextlib import closing
from loxodrome.ext.tables import open_map
from loxodrome.rules.run import Judge

with closing(open_map(park.schema, post=points)) as on:
    with closing(Judge(on.schema, park.rule("post.clear"))) as judge:
        report = on.keep("run.lox", [judge], record_passes=True)
```

Give judges with one schema and profile. This compiles the trusted Python
rules and returns a fresh sandboxed whole-map report. To get a fresh report
later, use `from loxodrome.rules.keep import replay` and call `replay("run.lox")`.
The database, loader, PROJ and table extras can all stay behind.

## What travels

**The file holds the whole loaded map and the rules. Treat it as private
as both.** It includes rejected rows' evidence, coverage, the schema layout,
compiled rules and measurements, settings, budgets, report and engine version.
Replay checks sizes and digests and runs modules in the usual sandbox.
Digests detect damage. They cannot establish who wrote the file.

[Format 1](../contract.md#kept-runs) uses [compressed JSON rows](../bench/keep.md)
with whole nanodegrees and micrometres. A refused input stays verbatim so
the engine can try it again. With the Arrow extra, call
[`kept_to_arrow("run.lox")`](tables.md#export-a-kept-map) for a table per supplied kind.
