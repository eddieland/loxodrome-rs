# A schema promises only what its author says

A map is evidence. An admitted value is a promise to a rule. Keep the original evidence, validate once at reading and expose only views whose promises hold. A slide with a partial survey can still break the length limit. Nobody gets to measure its drop as zero.

## Three choices for one property

The [mixed schema](mixed.toml) and [rows](mixed.json) use three kinds of park lines. All three require a plan. Write a Z unit and datum only for the two types that carry heights.

| Choice | Schema on `geometry` | Row example | At read time |
| --- | --- | --- | --- |
| Require every height | `holds = "line_z"`, `required = true`, `unit = "mm"`, `datum = "park-bench-1"`, `severity = "error"` | `[[0,0,950],[30000,0,0]]` | Both measured. Replacing 0 with null makes a finding and withholds the Z view. |
| May be missing | `holds = "line_maybe_z"`, same unit, datum and required plan | `[[0,0,950],[30000,0,null]]` | Known at one vertex, absent at the other. No finding for absence. All nulls allowed. A supplied malformed value still breaks the type. |
| Say nothing about height | `holds = "line"`, `required = true` | `[[0,0],[30000,0]]` | A plan. No height check or accessor. A third ordinate violates the declared shape. |

The word `required` currently governs the property. The Z promise comes from its type. A future optional *property* of type `line_z` has either no line or a complete survey. Distinguish that from a line with partial readings. Give each independent check its own severity in the final schema. The experiment uses one severity per property.

Here `slide`, `walk` and `fence` are the water slide, creek walk and fence from the mixed schema. A rule author can use the following expressions.

```python
z: int = slide.geometry.start().height_um()
sample: int | None = walk.geometry.start().height_um()
if sample is not None:
    surveyed = sample
run = fence.geometry.length()
# fence.geometry.start().height_um() fails at build
```

```rust
let z: i64 = slide.geometry().start().height_um();
let sample: Option<i64> = walk.geometry().start().height_um();
if let Some(surveyed) = sample { /* use it, including zero */ }
let run = fence.geometry().length();
// fence.geometry().start().height_um() has no such method
```

```typescript
const z: number = slide.geometry.start().heightUm();
const sample: number | null = walk.geometry.start().heightUm();
if (sample !== null) { /* use it, including zero */ }
const run = fence.geometry.length();
// fence.geometry.start().heightUm() fails type checking
```

A rule that needs a missing optional sample can return a gap, or apply its own explicitly justified alternative. Testing truthiness would lose zero. Required `sill_um` is likewise `door.sill_um`, `door.sill_um()`, `door.sillUm`, with plain int, i64 and number. The [Rust rule](../../tests/garden/rules/door_height.rs) subtracts it without `?`. A rule can still fail to get a derived value, for example a slope over zero horizontal run.

**Prefer separate surveyed types.** A line of type `GeoLineZ` can be measured in plan. Use the same length method, a plan-typed argument in Python or TS or `let plan: GeoLine = line.into();` in Rust. A plan cannot flow to a surveyed argument. Neither can a partial survey without proof. Make this a one-way view change on the same storage. Do not silently bind an old compiled module to a new digest. A plan rule can be rebuilt for the surveyed kind.

A single `line` with a runtime heights option is easier on importers and yields fewer type names. A plain nullable height then forces every complete survey through an unnecessary branch and lets a flat-only rule compile a nonsensical read. An option that specializes the generated type **at build** can be equally sound. It still needs the same three rule-facing types, plus validation of option combinations. Prefer writing the distinction directly in `holds`.

The strongest objection is a park where surveying progresses one segment at a time and the owner wants to keep one stable line id and one set of rules. For this use one plan with optional samples if completeness is genuinely unspecified. If one class **must** be surveyed and the other need not be, two named kinds read best. Share a plan helper. Two properties make sense for genuinely different sources, say design route and optional as-built survey, and require a primary. Duplicating identical XY invites drift. A single optional complete geometry works when the entire survey may be absent, but loses the unsurveyed plan if it is the only shape.

## Read the findings, then follow the cause

In [park.json](../../tests/garden/park.json), slide `old/@` has two readable positions and one good height. Its [profile](../../tests/garden/review.toml) lowers the general height severity to warning and excepts this one slide as info with a reason. From the [complete report](report.json), abridged here

```json
{
  "findings": [
    {"rule":"schema.height","key":"schema.height/old%2F%40@geometry","subjects":["old/@"],
     "property":"geometry","found":1,"expected":2,"measured":1,"unit":"vertices",
     "limit":{"name":"required","value":2,"where":{}},
     "at":{"lon_ndeg":15000,"lat_ndeg":70000},"original_severity":"error",
     "severity":"info","why":"Fenced off until the new survey."},
    {"rule":"chute.length","subjects":["old/@"],"measured":1670,"unit":"mm"}
  ],
  "gaps":[{"rule":"chute.drop","subjects":["old/@"],"reason":"schema",
           "cause":"schema.height/old%2F%40@geometry"}]
}
```

The engine issues one finding per broken promise and subject, even if no rule uses it. A height check counts conforming vertices, supplies the expected count and locates the first defect. A required scalar reports zero of one, with the primary pin if possible. `detail` distinguishes absence from an invalid value. Use original ids in `subjects` and the result key’s escaped target for the canonical property. A source occurrence needs the table and one-based row when it lacks a unique id. Do not infer identity from the pin, the display name or the field order. A gap has its own rule key. Join `cause` to the **complete** finding key. Keep every defect, cite the first blocking one in schema order and reserve a list for multiple causes later.

A warning, an exception or a profile change affects triage only. It cannot supply data, remove a dependent gap or turn an unjudged call into a pass. Require a reason for every override. Carry the original severity and applied reason. The prototype selects exceptions by exact id within a check, after its global override. Add property and kind scoping, precedence checks and unused-exception notes through the common profile reader before release.

## Where to stop

| Boundary | Response |
| --- | --- |
| Incoherent schema, ambiguous primary, invalid unit, rule using a missing capability or a false dependency declaration | Refuse at build or module admission, with the declaration and operation. No map could fix the rule. |
| No readable document, unknown table, corrupt header or absent or conflicting coordinate system | Refuse the whole map atomically with one sentence. A reporting host can carry a single fatal diagnostic. No schema finding or verdict. |
| Non-object, missing or unreadable id, all claimants to a duplicate id, or no usable required primary plan | Retain source evidence, emit validation failure, no live thing. Never choose the first duplicate. Record a source gap for each identifiable job, including known link occurrences. With no id there is no individual subject to pass. Use occurrence keys for diagnostics and conservatively mark affected searches and links. A kind declared without geometry can itself be valid. |
| Bad required scalar or Z, unreadable secondary plan with sound primary | Withhold the failed view. Continue to judge on sound views. On edit invalidate both successes and failures touched by the change and revalidate neighbours. |
| Optional absent, or a property the schema does not demand | The former has an explicit empty case, the latter makes no presence promise. A rule requiring an undeclared property is a build error. Keep legacy omission (unknown) distinct from explicit null under `may_be_none`. |
| Undefined measurement on valid inputs, budget or module fault | A genuine measurement gap or a stopped rule under existing semantics. Never relabel a trap as bad data. |

### How to know what a rule needs

* **Declare before calling.** Generate a dependency set per subject and view. Include property reads, plan versus Z, settings selectors, link ends, helper and measurement summaries. The trial settings `needs = ["geometry.z"]` and `needs = ["handle.z","sill_um"]` demand complete values. `needs = []` requests just the admitted plan. Omission conservatively requires all the subject’s promises. These are module facts at build, never profile choices. Test a row's failed checks against this set before invoking the module. A dense bitset needs roughly one bit per promise per row, or store sparse failures and do one cheap clean-row test. A conditional read can block an otherwise viable branch.
* **Observe at the boundary.** A valid plan handle can lead to a guarded Z accessor. Table lookups know the owning row and field. Preserve that provenance through places and helpers. A failed read must unwind **before** returning a number, mark the invocation blocked in engine state and discard staged measurements, passes, names and emissions even if a caller catches an exception. Use a distinct host signal or checked lowering at imports. A NaN, panic or dummy zero is insufficient. This costs a check per risky read and bookkeeping for edits but handles conditional branches accurately.
* **Use both in production.** Infer obvious imports in the compilers, check explicit claims, preflight direct reads and guard transitive or data-dependent reads. Rust can embed indices and opaque measurement modules can read through links. Examples and previously observed executions cannot prove a negative. Require summaries or conservatively demand every reachable promise until guarded. A forgotten dependency is a module error. Never trust a free-form list to grant access to bad data.

An absent candidate does not cause a read. Keep omitted plan envelopes and known forward ids outside the live columns. Test missing incoming links even for a count of zero. If the location is unknowable, every search of that kind may be affected. If known, intersect using the requested radius. Preserve this evidence with checked pieces, completeness of tables and cache keys. Recompute gaps on repair. A known source with missing Z alone must not poison spatial searches of its plan.

### Built-in findings or a list of problems?

The separate list on `judge/bad-rows` is simple, keeps import diagnostics visible to tools without a rule runner and already has source evidence and stable codes. Whole-row exclusion is safe but hides the short slide. Two channels for actionable failures also mean two severity filters, exception mechanisms and ways to count failures. **Use one engine validator and one stream of actionable findings.** Expose it as a validation-only operation too. Keep `problems` for fatal input or transport diagnostics and provide a projection for old consumers. Never emit and count the same check twice. The choice of report channel is independent of whether a view is safe.

## Further promises in order of worth

“Today” here is main before the sketch. A schema should enforce stable data invariants shared by every consumer. Leave policy, changing safety thresholds and facts requiring a judgement to rules.

| Rank and promise | Today and proposed read check | Reading cost | Python | Rust | TypeScript |
| --- | --- | --- | --- | --- | --- |
| 1. Required property and total Z | Omission can still mean unknown today. Add typed presence, unit and exactness checks. Implemented for whole numbers and selected geometries. | One test per cell, linear vertex scan | Plain int, no missing branch | i64 without `?` | number, no null check |
| 2. Line has two distinct places | Today two positions suffice. Require a distinct XY witness per part. | Linear, constant space | Endpoints available | No empty path Option | No undefined first entry. Still guard zero run between chosen points. |
| 3. Closed simple rings and interior holes | Area today closes implicitly, accepts even-odd outlines, has no holes. Require strict new polygons, keep legacy semantics. | Linear structural scan plus edge tests, potentially quadratic. Add spatial pruning and limits. | No manual closure | Valid ring iterators | No optional shell. All three can trust fill. |
| 4. Exactly one existing link of the right kind | Single link, multiple minimum and target checks exist. No total typed reference. Resolve after indexing ids and track invalidation. | Expected linear in rows and links, reverse index and cross-piece evidence | Direct linked object | Direct handle instead of fallible lookup | Non-null target. Its other promises still checked separately. |
| 5. Inclusive numeric range | Quantities and choices today, profile limits have ranges. Add optional intrinsic property bounds after unit conversion. | Two comparisons per supplied number | Plain number, no domain guard | Plain value or checked newtype | Number, optionally branded. No proof after arbitrary arithmetic. |
| 6. Exactly one of two properties | No general exclusive choice today. Prefer a tagged variant if repeated demand warrants it. | Two presence bits plus discriminator, harder edits and generation | Narrow a union | Exhaustive enum match | Discriminated union. Two unrelated optional fields would still permit both. |

Only the first row is the general validation experiment. The polygon reader performs basic topology checks to make holes meaningful. There is no general constraint language.
