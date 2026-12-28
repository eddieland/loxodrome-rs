# Read a report

Start with [the trial run](tutorial.md#find-b-on-the-map).
Keep the original map, rules and settings. Even a change to whitespace
in the map changes its digest.

```bash
uv run lox explain tree.load/B --map data/rows.json --report run.json
```

Check the build and the measurement. B has four apples, one over the
limit. Open `trees.html` to see the location.

## Read the JSON in order

1. Check `problems` and `stopped` before trusting a verdict.
2. Read `findings`. Match each `key` and its ordered `subjects`.
   A `schema.` finding identifies a broken promise in the data.
3. Read `gaps`. Check `reason` and `about`. Follow `cause` back to a
   schema finding when present. Also check `missing_tables` and `not_in_data`.
4. Read `tried` separately. This is where the trial puts B and C.
   Trial findings do not affect the exit code.

## Which rows were checked?

```{include} ../results.md
:start-after: "whether judged whole or in pieces."
:end-before: "## Which build ran?"
```

[A missing finding needs more evidence](compare.md).
