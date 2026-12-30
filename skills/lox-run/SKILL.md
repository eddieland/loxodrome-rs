---
name: lox-run
description: Run loxodrome rules, review results, trace a key, make an offline report or compare runs. Decide what the evidence proves. Use lox-debug to repair a surprising result.
---

# Judge a map

In the trusted schema folder substitute your map and key. Source builds
import Python and can rewrite it. Add the same settings profile to each
source command when one applies.

```sh
lox judge . --map map.json --json --record-passes > run.json
lox explain 'bin.fill/B' . --map map.json --report run.json --json
lox report . --map map.json --report run.json --out inspection.html
```

A trailing `--json` on judge keeps the portable report. Put `--json` before `judge`
with the same inputs for a full response with CLI metadata. Automatic harness output may
show only ten items per list. Read `cli.page.totals` and append `cli.page.more`
for another page. Check `cli.problems`, `cli.next` and `unmeasured`.
An empty return provides no evidence of a pass.

Check runs each Python rule’s examples in Python and WebAssembly. Compile only builds.
The wheel builds Python only. For mixed folders and duplicate ids across
languages, run `make judge use=FOLDER map=FILE json=1` in a checkout.
Inspect `stopped` and `tried.stopped`. These exit codes apply to the judge command.

| Exit | Meaning |
| --- | --- |
| 2 | Setup or usage error. Fix it first. |
| 3 | Refused map. Read fatal `problems`. No verdicts. |
| 1 | Active rule set aside. Read `stopped`. |
| 4 | Active rule or schema findings, even warnings. Read the report. |
| 0 | None of those. Check coverage anyway. |

Check `missing_tables`, `not_in_data`, `gaps` and separate trial results
under `tried`. Trials do not set the exit status. An incomplete search
inside an `emit` callback affects only that target. Several targets can
share one gap on the parent if the search ran outside the callback.
Breaches stand in either case.

Explain reruns one key. Check build warnings, then inspect every
occurrence. Verify the row, units and drawing against the source.
Follow a gap's `cause` to any schema finding. Compute the reading by
hand. Check whether the limit uses the rounded or full reading.
Verify the applied limit, exception and profile against the requirement.
Bad input needs correction. A wrong reading or policy needs a rule or
settings fix. Report a real violation only when the input, measurement
and policy all hold.

Report writes offline HTML. Check omissions before printing. Keep
the full JSON. For sharing a repeatable run, interpreting a key or
deciding whether a disappeared finding was fixed, use
[the evidence checklist](references/evidence.md).
