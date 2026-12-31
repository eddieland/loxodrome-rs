# Read a report

Start with [the trial run](tutorial.md#find-b-on-the-map).
Keep the original map, rules and settings. Even a change to whitespace
in the map changes its digest.

```bash
uv run lox explain tree.load/B --map data/rows.json --report run.json
```

Check the build and the measurement. B has four apples, one over the
limit. Open `trees.html` to see the location.

## Keep a run for replay

A JSON report records answers. It cannot restore the inputs. To repeat
the trial, run it again while you still have the same map, rules and
settings. Include the original profile if you used one. Save the archive
during the judgement.

```{include} ../keep.md
:start-after: "## What travels"
:end-before: "[Format 1]"
```

```bash
uv run lox judge . --map data/rows.json \
  --record-passes --keep trees.lox
```

`--keep` preserves the usual [judge exit status](judge.md).
To replay elsewhere you need only the archive and the base wheel.
These commands also work in the original project.

```bash
uv run lox replay trees.lox
uv run lox explain tree.load/B trees.lox
uv run lox report trees.lox --out replay.html
```

```{include} ../keep.md
:start-after: "## Check the replay"
:end-before: "[Report](report-file.md)"
```

Expect `Same answer` and exit 0 from replay. B still breaks the limit.
Check the trial tab in `replay.html` just as in `trees.html`.

## Read the JSON in order

1. Check `problems` and `stopped` before trusting a verdict.
2. Read `findings`. Match each `key` and its ordered `subjects`.
   A failed decision gives a `reason` in place of a measurement and limit.
   A `schema.` finding identifies a broken promise in the data.
3. Read `gaps`. Check `reason` and `about`. Follow `cause` back to a
   schema finding when present. Also check `missing_tables` and `not_in_data`.
4. With `--record-skips`, read `skipped` for the subjects and reason of
   each explicit skip. Use `--record-passes` separately for passing keys.
5. Read `tried` separately. This is where the trial puts B and C.
   Trial findings do not affect the exit code.

## Which rows were checked?

```{include} ../results.md
:start-after: "whether judged whole or in pieces."
:end-before: "## Which build ran?"
```

[A missing finding needs more evidence](compare.md).
