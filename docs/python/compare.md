# Compare two runs

Use [Judge a map](judge.md) to save `active.json` with `trial = true` removed and
`--record-passes` enabled. The tutorial’s `run.json` is a trial and lacks
pass keys. Leave the schema, rule and settings
alone. Change B to three apples in a new copy of the map.

```python
import json
from pathlib import Path

rows = json.loads(Path("data/rows.json").read_text())
rows["tree"][1]["apples"] = 3
Path("next.json").write_text(json.dumps(rows))
```

```bash
uv run lox judge . --map next.json --json --record-passes > next-run.json
```

Compare **active** keys. Keep repeated occurrences. A missing finding alone
proves nothing. B might have been deleted or left without a count.

```python
import json
from pathlib import Path

before = json.loads(Path("active.json").read_text())
after = json.loads(Path("next-run.json").read_text())
key = "tree.load/B"
assert [f["key"] for f in before["findings"]] == [key]
assert after["passed"].count(key) == 1
assert after["gaps"][0]["key"] == "tree.load/C"
```

B now passes. C still has no verdict. For other maps, check `builds`
and the settings before comparing. A trial pass in `tried.passed`
does not settle an active finding.

If you keep the rule on trial for both runs, use the same flag on both.
Compare `tried.findings` with `tried.passed` and check `tried.gaps`.
