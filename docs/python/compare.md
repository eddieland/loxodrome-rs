# Compare two runs

## Save the first run

Start in the [tree folder](tutorial.md). The tutorial’s `run.json` is a
trial and lacks pass keys. Remove `trial = true` from `rules/tree_load.toml`
and record the active verdicts. Expect [exit 4](judge.md) for B.

```{include} judge.md
:start-after: "Keep the map and the settings with your result."
:end-before: "Exit **4**"
```

## Change only the map

Keep the schema, rule and settings fixed. Change B to three apples in a
new copy. Run each Python block with `uv run python` in the same folder.
Return to the shell between blocks.

```python
import json

with open("data/rows.json") as source:
    rows = json.load(source)

rows["tree"][1]["apples"] = 3
with open("next.json", "w") as target:
    json.dump(rows, target)
```

```bash
uv run lox judge . --map next.json \
  --json --record-passes > next-run.json
```

## Match the same key

Check `problems` and `stopped` in both reports first.
Compare **active** keys, including findings with `no_place`. Keep repeated occurrences. A missing finding alone
proves nothing. B might have been deleted or left without a count.

```{include} ../results.md
:start-after: "at that coarser level."
:end-before: "| Where | How to opt in |"
```

```python
import json

with open("active.json") as source:
    before = json.load(source)

with open("next-run.json") as source:
    after = json.load(source)

key = "tree.load/B"
[warning] = before["findings"]
assert warning["key"] == key
assert after["passed"].count(key) == 1
[gap] = after["gaps"]
assert gap["key"] == "tree.load/C"
```

B now passes. C still has no verdict. For other maps, check `builds`
and the settings before comparing. A trial pass in `tried.passed`
does not settle an active finding.

If you keep the rule on trial for both runs, use the same flag on both.
Compare `tried.findings` with `tried.passed` and check `tried.gaps`.
