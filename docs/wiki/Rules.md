# Rules

A rule judges one thing or one link at a time. It can return one measurement or emit one for each target or crossing. The engine decides whether each value breaks a limit and writes the finding. Start with [[A tour]] to see one run, or [[Debug a rule]] if the result surprised you. [AGENTS.md](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md) covers writing the rule.

See [what stays stable for authors](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rule-stability.md)
and [which old rules still build](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rule-history.md).

Run `lox upgrade FOLDER` to preview [repairs](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rule-changes.md)
and add `--write` to apply them.

[Build a folder together](https://github.com/eddieland/loxodrome-rs/blob/main/docs/many-rules.md)
to reuse unchanged modules and see which files failed. In a checkout, `make judge`
also reuses [[Rust and TypeScript]] builds.

## Where does a finding get its position?

The rule can point anywhere it has a valid place. In `post.clear` it chooses the closest point on the net. In `swing.room` it makes no choice.

| Field | Source |
| --- | --- |
| `at` | The place returned with the measurement. Use `.at(place)` in Python or Rust, or `at: place` in TypeScript. With no explicit place, the engine uses the **first drawn position of the first thing judged**, also for a link. If any kind in the key declares a drawing and the first subject has no position, supply a place or the finding fails. |
| `shown` | Extra labelled places from `show`. [post.near](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_near.py) points at a post and shows the near point on its frame. |
| `subjects` | Judged ids and any other things the rule names. Adding a name leaves the pin alone. |
| `limit.where` | The exception that supplied the limit. An empty object means the general limit. |

For [an unsigned permit](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/permit_signed.py), the default gives `at: null` and `no_place: true`. Every concrete kind in the key must lack geometry, including the other end and any emitted target. Optional or inherited geometry counts. A null pin on a damaged drawing lacks this marker. An absent optional drawing on the first subject gives a gap when the rule needs the default pin. Both the gap and the unpinned finding keep named witnesses in `shown`. Give an explicit pin with `.at(spot)`.

[Rule::measured](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs) takes a place, and [pin.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/pin.rs) writes it as `lat_ndeg` and `lon_ndeg`. A compiled rule leaves a place handle at byte 24. A negative value requests the default. Test `an_example_says_where_a_finding_points_and_what_it_shows` in [judge_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs).

In the “A little more” example for `post.near`, slide S runs from (0, 0) to (4, 0) and links to post P at (2, 0.6), in metres east and north. The rule judges the link from S to P, then explicitly points at P.

```python
near = frame.nearest(post.place())
return Measured(post.place().distance_to(frame)).at(post.place()).show(near=near)
```

The rule measures straight to the frame. The shown foot lies on a 0.1 mm grid and can round a borderline reading the other way. The 600 mm gap exceeds the 500 mm maximum. In the equatorial run, these are the finding's fields for the pin and the additional place. Without the explicit `.at(post.place())`, the pin would go to the start of S, the first thing judged.

```json
{
  "key": "post.near/S/P",
  "subjects": ["S", "P"],
  "at": {"lat_ndeg": 5426, "lon_ndeg": 17966},
  "shown": {"near": {"lat_ndeg": 0, "lon_ndeg": 17966}}
}
```

## One judgement

The host asks `judge_begin` how many times to judge a row. A link can occur more than once. `judge_at` prepares each occurrence and clears temporary storage. It can skip a judgement, for example if the rule is off. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-host-does) lists the calls.

**If the rule stops, it loses its partial report.** `judge_said` returns an error. Half a list of findings could look like a complete one. A gap is different. It records a completed attempt without a verdict.

`emit` saves all readings, names and places for one target or crossing. Put reads in the callback to keep missing answers local to that emission. An unanswered read while choosing targets can cancel the whole call. A search inside the callback needs its centre there, even if the rule took the place earlier. An undrawn centre gives a gap for just that target. A shared search missing neighbours keeps the breaches and gives one gap for the passing targets. The callback must supply one measurement or a reason for a gap. Supply additional readings with `also` before each emission. An empty return lets the host finish the staged measurements with `judge_emitted`. An uncertain limit affects just that comparison. A rule that searches for targets should cover the full range of allowed profile limits. On a map edit, replace all results from each affected first thing.

With `remember` enabled, the engine keeps every target, even a pass or a reading that gave no verdict. After a limit edit, the engine uses the same [key builder](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs) as a fresh run and compares each reading again. See the [three targets with reserved characters in their ids](https://github.com/eddieland/loxodrome-rs/blob/main/docs/numbers.md#three-readings-from-one-post). A gap returned by the rule itself cancels the pending measurements and is saved with its names. Checked pieces need a new plan for a new profile.

Once the rule has finished, `judge_said` sorts the findings and gaps and hands the lists to the report. Both here and when the native host gathers several rules, the lists already contain JSON values. Moving them into the report saves a copy of each finding and its places.

## The limit

The rule declares the name, type and direction of each limit. Python supplies the numbers in the decorator by default. A separate settings file works for all three languages. A quantity limit has a unit suffix, such as `_mm`. By default the engine rounds to that unit before comparing. With `AtMost("max_gap_mm", Length, exact=True)` a reading of 1500.3 mm breaks a maximum of 1500 mm. See [[Exact positions]] for what the grid can change. A whole-number limit has no unit suffix. `make try` looks for trouble near the threshold.

An exception sets another limit for some things, by a property that the schema lists in `limits_by`. If several hold, the innermost place decides. The engine follows a link back to the same kind. In `tests/park` a corner can lie in another corner.

A flag works like a choice with two values. Write `where = { staffed = false }` for one value, or `any = [{ staffed = true }, { has_rail = true }]` for either kind of help. If staff are present, a missing rail flag makes no difference to this exception.

With a missing selector, the engine considers all possible limits. [[Missing values]] walks through a swing whose age group is missing. For a required choice with an exception for every possible value there is no extra general case. An optional choice can also be empty.

A rule on a link holds each end against its own limit. If both are broken, the one with the higher severity is told. When one end certainly fails and the other might fail, the report gives the certain limit and the highest severity of any limit that the value could break at either end. Judge a forward link. A computed reverse link cannot be the link the rule judges.

A measurement can give a lower or upper bound and name an unfinished branch. The engine checks every possible completion. If the result depends on that branch, its reason and id go in a gap. A finding reports `bound` when the value shown is bounded. A declared horizon caps the default, exceptions, range and profiles.

For a number reviewed once for the folder, see [shared settings](https://github.com/eddieland/loxodrome-rs/blob/main/docs/numbers.md#share-a-number).

In `where`, bare `false` selects an optional choice or link with an explicit null. For a flag it selects false.

Use `Below` or `Above` when equality itself is a fault.

For one measurement that fails strictly between two settings, use [a band](https://github.com/eddieland/loxodrome-rs/blob/main/docs/numbers.md#fail-between-two-values). The finding gives both ends.

With several limits, supply the additional readings with `also`. If every assignment of the unknown flags breaks a limit, give one finding. Prefer a limit that always breaks, then declaration order. `limit.certain` describes the named limit and `limit.alternatives` lists the other possible breaches. Use the highest severity of any failure. A gap names the first selector that can change the verdict with the others fixed. See the [platform and exit example](https://github.com/eddieland/loxodrome-rs/blob/main/docs/numbers.md#when-the-flag-is-missing).

Rules with inputs, multiple limits, a band, `Below` or `Above` need examples for each default edge. The [example checker](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/example.rs) looks for a pass and a finding that names the limit under test. Keep the other limits satisfied.

**Rounded readings and counts** use whole units. Check the values after rounding.

| Limit | Pass | Finding |
| --- | --- | --- |
| `AtMost` or `AtLeast` | At the limit | One unit beyond it |
| `Below` or `Above` (`break_at`) | One unit on the allowed side | At the limit |
| Band | At each end | One unit inside each end |

**Exact readings** use the full measurement. Give a pass and a finding, each within one named unit of the edge. Equality passes for `AtMost` and `AtLeast`. It fails for `Below` and `Above` (`break_at`). Give both examples at each end of a band. Both endpoints pass. Only readings strictly inside the band fail.

A drawing need not hit equality for an exact limit. The expected verdict must hold at every test location.

## Settings

A rule can read inputs such as a search distance. A host can keep readings on an unchanged map with `remember`, then `lay` new settings on the rule. Changing an input discards the readings. Changing a limit repeats the comparisons. See [the park example and when to run again](https://github.com/eddieland/loxodrome-rs/blob/main/docs/numbers.md#when-to-run-again).

[`settings.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/settings.rs) interprets settings and profiles. Python translates decorator settings into the same TOML. A host hands over texts. If each host read them, there would be one reader in each language, and the smallest difference would be another verdict.

- **`fill`** puts the file into what a rule says about itself, when a module is built. So a module is a whole rule and needs no other file.
- **`open_rule`** takes a newer file and a profile on top, when a map is judged.

Examples keep the settings from the build. Live maps use the current settings. The engine knows which maps it drew itself. Without that, a profile with another limit would make sound examples fail.

A profile is checked against its rule. It cannot silently loosen an exception. An override for a place where the rule is off may need `off = false` to take effect. Otherwise the engine can refuse it as ineffective. The engine's `rule_notes` provides messages that the host puts in the report's top-level `notes`.

`trial` and `when` only go through the engine. See [[Hosts]] for how the host acts on them.

## Findings and gaps

Look up the version and digests once per rule id in `builds`. A finding records the rule id, version, measured count, unit, severity, limit and places above. The key combines the rule id and the judged ids. An emission adds its target after `@`, so `post.room/P@A` judges P alone. A place along the first thing adds `#vertex` or `#segment:longitude:latitude`. Split at `#`, `@` and then `/` before decoding `%23`, `%2F`, `%40` and `%25` in each id. A change of value or version leaves that key alone. Keep repeated keys. [[Judging in pieces]] explains why repeated keys matter.

A **gap** means no verdict. Both findings and gaps give `key` and ordered `subjects`. A gap on a link names both ends when known. Read `reason` and `about` together. See the [report reader's guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md).

| Reason | Inspect |
| --- | --- |
| `missing_value` or `missing_height` | An unknown property or a missing height needed for this reading |
| `missing_link` | An unknown list or too few links |
| `missing_table` | A search or link needs a table that the map omits. See `about` for its name. |
| `outside_coverage` | A search or link can extend beyond a table's declared window. See `about` for the table. |
| `unknown_incoming` | A reverse list may be incomplete. See `about` for a source id. |
| `missing_thing` | A missing dependency without a schema finding |
| `owner_not_selected` | The earlier end of a symmetric pair lies outside a Python selection |
| `schema` | A required read failed. Match `cause` to the key in `findings`. |
| `too_short` | The requested place or stretch could not be made |
| `horizon` | The rule stopped its walk at its declared maximum and the comparison needs more |
| `beyond_reach` | A search from a linked shape extends beyond the allowance |
| `arithmetic` | A checked operation such as division by zero or a negative square root |
| `cannot_measure` | The rule's reason for declining this measurement |
| `not_in_data` | A forward property with no live column. The report counts these by property. When rows exist but omit an ordinary value, expect individual `missing_value` gaps. |

## Examples

An example is a small map in meters and what the rule says about it. [`example.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/example.rs) draws each at four places on the Earth: at the equator, in the middle of the north, near the line where the date changes, and far north. At three of them it is also turned. This can expose a rule that mistakes degrees for lengths. An example that says `north_up` is moved and not turned.

A place in a finding counts as the expected one within 2 mm, since a position lies on a grid. An exact comparison can expect `mm(1500.3)`. Use `.within(mm(0.2))` on an expected finding to allow the drawing to move a little. A change of verdict still fails the example.

The hosts judge each example forwards and then backwards. A rule that keeps something from one thing to the next is mostly right in only one of the two orders.

A rule needs at least one example with a finding, or the engine refuses it. A rule that never finds anything would hold in all others.

**That the examples hold does not say that the rule is right.** It says that the code does what its author worked out by hand. So `make try` goes further ([`trying.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/trying.rs)): it changes the limit a little, or takes a value away, and looks whether an example notices. For that it changes what the rule says about itself and never its code. So it works for each language.

## What would break it

- **A limit that a rule compares by itself.** Then no exception, no profile and no "not known" works for it.
- **A host that reads the settings, or passes over a step.** Tests in [`judge_tests.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs) hold the engine, and `make test-native` compares the hosts.
- **A new name in the TOML that an engine from before passes over.** Every name that is not known is refused, and that has to stay so.
