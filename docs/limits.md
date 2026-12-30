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

## Several numbers in one rule

A chute has a maximum platform height, a maximum exit height and a minimum
run worth checking. Put the extra values, reasons and ranges in `[numbers]`
in the same file. A reviewer can allow a higher exit when either flag is true
by putting this line above that table.

```toml
except = [{ any = [{ staffed = true }, { has_rail = true }], max_end_mm = 450 }]
```

The rule reads the minimum run. The engine compares both heights and names
the broken limit in a single finding. When a rule emits several measurements,
a reviewer can [compare every target again](numbers.md#three-readings-from-one-post)
after a limit edit without repeating the search.

[Share a number across rules](numbers.md#share-a-number) ·
[Write and test the rule in Python, Rust or TypeScript](numbers.md).

## Limits for others, and rules on trial

A profile overrides the settings of several rules without a rebuild. Here a winter survey tries a stricter limit for [swing.room](many-rules.md#rules).

```toml
["swing.room"]
version = 1
min_room_mm = 1300
trial = true
why = "In winter they wear thick coats. First we want to see what it finds"
```

- **`range`** in the file of the rule says what others may set. Without it, nobody else may set the limit.
- **`version`** is that of the rule for which the number was chosen. The engine refuses a profile for another version.
- **`except`** works as beside the rule: another limit or severity by one of the `limits_by` of the schema, or `off = true`. A profile that would loosen an exception of the rule without naming it is refused, with what to write.
- **`trial = true`**, here or beside the rule: its findings stand in `tried` in the report, and count for nothing. A new rule begins so.
- **To try a new version beside the old one**, give it a file and an id of its own, `swing.room-next`, on trial.

From the checkout after `make test-native`, run

```bash
target/debug/lox-judge --profile example/data/busy.toml page/schema.json example/data/playground.json page/swing_room.py.wasm
```

If a file such as `swing_room.py.toml` lies beside `swing_room.py.wasm`, it holds in place of what the module was built with. A page hands both over as texts: `new Rule(core, schema, bytes, [], { file, profile })`. If the profile does not fit, that throws: hand what it threw to `report(core, rules, profile, refused)`, which names it in `stopped`. All that these files can say is in [`contract.md`](../contract.md#the-file-beside-a-rule-and-a-profile).
