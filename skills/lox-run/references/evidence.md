# What does the report prove?

## Two runs

Judge both maps with pass recording. Save each JSON separately.
Require the same schema, active rule, settings, helpers and profile.
Check `builds` for the rule version and module digest. A source digest
alone omits helpers and settings. A changed build requires review.
For different rules, rejudge both maps with one build to isolate the data.

Compare full keys as multisets. Call a finding fixed only if **every**
previous occurrence was an active finding and the same number of active
passes came back for that key. Check id continuity too. No pass list
means no evidence. An empty list records zero passes. Neither a gap,
skip, removal, stop, trial pass nor missing table clears a finding.
Schema findings have no matching passes. Check repaired input separately.

Keep repeated links. A slash separates judged ends, `@` starts targets,
`#` identifies a vertex or station. Split before decoding escaped ids.
Quote the whole key. Check `subjects`, `at` and `bound`. A lower bound
may prove a failure without giving an exact reading. If `limit.certain`
is false, inspect `limit.alternatives` before naming a broken limit.

## Send a reproducible judgement

Keep the run on the original inputs. The archive contains the **whole
map and compiled rules**. Protect it accordingly.

```sh
lox judge . --map map.json --json --record-passes --keep run.lox
lox replay run.lox
lox explain 'bin.fill/B' run.lox
lox report run.lox --out kept.html
```

Replay needs only the wheel and archive. Exit 0 means the answers agree,
even for a refusal. Exit 1 means differences, 2 means it could not run.
Explain returns 0 even for a finding or absence. Report can write a page
on 4, 1 or 3. Check the status and the page.

With saved JSON instead, keep the exact map bytes, rules and overrides.
Report checks results again. Explain compares builds. Neither can
restore lost inputs. For a profile add `--profile` and its file name
on source runs. A kept run already contains the profile.
