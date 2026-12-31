---
name: lox-profile
description: Measure and speed up a slow loxodrome rule. Find expensive calls, investigate growth and verify unchanged answers. Excludes settings profiles.
---

# Measure before editing

Use a trusted folder. Source commands import code and can reformat it.
Substitute a representative map and your rule. Include long lists,
dense areas and difficult rows. Keep the source, settings and input
fixed for the baseline. Judge may return 4 for findings.

```sh
lox judge . --map map.json --record-passes --json > before.json
lox profile rules/bin_fill.py --map map.json --against clean
```

Read the busiest lines, slowest ids, repeated engine calls, growth
and **Try next**. No line samples? Use a larger map. Separate startup
and compilation from judgement. Read [costs and common fixes](references/cost.md)
for a noisy run or a suspected hot loop.

Change one thing. A repeated lookup may move out of a loop only if it
would be read on the same paths. With an empty list a new read can
turn a pass into a gap. Keep the order of uncertain reads. Bringing an
old `Measured` rule to `check` is a change of its own. Do it with lox-write
and never in the same step.

```sh
lox try rules/bin_fill.py --map map.json
lox profile rules/bin_fill.py --map map.json
lox judge . --map map.json --record-passes --json > after.json
```

The second profile compares with the previous module. Look for
**finds the same**. Also compare both JSON reports, including repeated
passes, findings, locations, gaps, trials, missing data and stops.
Account separately for changed build digests. Recheck empty and
unknown inputs. Reject any unexplained change.

Report the input size, costly line, before and after times, noise,
call counts and answer comparison. If the clock cannot tell, say so.
