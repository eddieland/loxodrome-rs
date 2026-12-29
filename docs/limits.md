# Review the numbers beside a rule

For new Python rules put [settings on the decorator](numbers.md#write-the-code).
The park shares these files across languages. Each pair shows the whole settings file before and after a park review.
The rule declares what each number
measures and which way it decides. All defaults and reasons live here.

### Chute clearance

```toml
# Before
severity = "error"
max_rise_mm = 120
why = "A short step onto the chute"
except = [{ where = { access = "assisted" }, max_rise_mm = 180 }]
```
```toml
# After
severity = "error"
max_rise_mm = 120
why = "A short step onto the chute"
except = [{ any = [{ staffed = true }, { has_rail = true }], max_rise_mm = 180 }]
```

List both flags in the schema's `limits_by`. One true suffices. A single
`where = { staffed = true, has_rail = false }` requires both entries.
If nobody knows about the rail and there is no staff, 120 passes, 121
has no verdict and 181 fails. Known staff settles it even with no rail data.

### Posts near a path

```toml
# Before
severity = "warning"
max_posts = 2
why = "Keep the approach open"
```
```toml
# After
severity = "warning"
max_posts = 2
why = "Keep the approach open"
range = [1, 4]
[numbers]
ahead_mm = { value = 3000, range = [500, 5000], why = "One short run" }
```

Changing the distance changes which posts count. Run the rule again.
Changing the permitted count only needs another comparison on the same map.

### A chute long enough to ride

```toml
# Before
severity = "error"
max_start_mm = 2000
why = "Height of the platform"
```
```toml
# After
severity = "error"
max_start_mm = 2000
range = [1500, 2500]
why = "Height of the platform"
[numbers]
min_run_mm = { value = 1000, range = [500, 1500], why = "Exclude short steps" }
max_end_mm = { value = 300, range = [100, 500], why = "One step down" }
```

The minimum run changes what gets measured. Both height limits can reuse
the measurements. If every flag combination fails, give one finding.
[Prefer a certain breach](numbers.md#when-the-flag-is-missing), then declaration
order. List other possible breaches and use the highest failing severity. For a local choice put
`max_end_mm = 250` with `version = 1` and `why = "Younger riders"` under
`["chute.run"]` in a profile. Examples still check the original defaults.

**Check before accepting.** A misspelling, quoted boolean, empty alternative,
wrong unit, fraction, missing reason or out-of-range choice is an error.
A stale version is refused. A legal value can still be in the wrong
scale, a range too wide, or a later exception more specific than intended.
Check a pass at each limit and a failure one unit beyond it in isolation.

**Two designs declined.** Dotted paths through a link leave the reader
guessing which parent, missing link or end of a pair decides. Keep selectors
on the judged things. Giving every number to rule code would hide comparisons
and require repeating the measurement after every edit. Only inputs go to code.
