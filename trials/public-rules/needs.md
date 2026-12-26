# What would remove the most work?

**Start with ordered windows and link coverage.** They help with the mechanics of finding the thing to judge and with the most damaging mistake, reporting a clean map after dropping missing inputs. For the two blocked results, the shortest path is a severity band on OS01 and a prepared overlay layer for QG09.

## Trial order

I assigned a helper when the rule or its input preparation performs at least one of its operations. The ID lists are the audit trail. A count is the number of rules that could use that contract. The next column excludes the four direct passes. A row can remove a detour without completing a rule. The proposed changes are starting points. The counts apply to the whole contract, so a smaller first change could reach fewer rules.

| Contract | Of 24 | With friction | Of 186 | Trial IDs |
|---|---:|---:|---:|---|
| Resolve links | 9 | 6 | 77 | ID09 LL01 JO32 OS21 OD27 LL10 JO08 KR08 AT14 |
| Measure geometry | 9 | 9 | 65 | QG18 AT11 LL02 LL03 QG16 OS21 OD06 OD27 AU03 |
| Walk a sequence | 9 | 8 | 62 | LL01 QG18 AT11 LL02 OI05 JO32 QG16 OS05 JO08 |
| Query nearby | 8 | 8 | 41 | LL03 JO32 QG16 QG17 OS05 OS01 OS21 AT14 |
| Summarize groups | 5 | 5 | 34 | KR01 OS21 OD27 JO08 AT14 |
| Overlay areas | 5 | 5 | 33 | QG17 OS05 OS01 AT14 QG09 |
| Compare lines | 3 | 3 | 24 | OI05 JO32 OS05 |
| Explore graph | 3 | 3 | 13 | JO08 KR08 AT14 |
| Evaluate road | 3 | 3 | 10 | OD06 OD08 OD27 |
| Read fields | 2 | 0 | 26 | JO15 ID09 |

A few assignments depend on where the map starts. ID09 needs its editor base joined even though the check itself only reads text. JO32 normally starts with lines, then needs candidate pairs and endpoint IDs. AT14 resolves an undirected neighbor list and uses the minimum component ID. OD27 counts matches grouped by target and needs lane-end positions. Its fixture supplies those positions. AU03 would still need the plane fit and OD06 the quadrature even with general metric support. KR01 uses exact grouping, so I did not count a proximity query. Only the two attribute-only decisions count for Read fields.

## Census order and the size of each change

| Rank | Helper | Reach / 186 | Smallest change worth trying | Change I would refuse |
|---:|---|---:|---|---|
| 1 | Resolve links | 77 | Return ordered occurrences with resolved rows, unresolved IDs and a coverage flag. Keep an empty known return distinct from an absent list. | Dropping unresolved entries before a count or a first-result check. |
| 2 | Measure geometry | 65 | Add frame-aware XY and XYZ distance on typed coordinates, returning unknown when any required ordinate is absent. | Inferring a missing height as zero or converting to display coordinates before comparison. |
| 3 | Walk a sequence | 62 | Expose indexed pairs and triples as judgments with explicit stored-only or close-once policy and gap markers. | Filtering unknown vertices and stitching the survivors together. |
| 4 | Query nearby | 41 | Add closed feature-box intersection and a stable nearest-k mode, each with explicit completeness. | Emulating top-k with a fixed hidden radius or replacing a candidate box by distance to a shape. |
| 5 | Summarize groups | 34 | Prepare a keyed index with count, distinct nonmissing values, missing count and representative ID. | Treating unknown keys as a single group or normalizing elevation spellings to numbers. |
| 6 | Overlay areas | 33 | Expose prepared validity, strict containment, covers and intersection area with a failure state. Keep void enumeration in a batch layer. | Calling every failed overlay an empty geometry, or testing only input vertices. |
| 7 | Read fields | 26 | Provide a typed tag decoder at import with absent, empty, malformed and parsed states plus declared defaults. | Global truthiness or an implicit zero for every malformed count. |
| 8 | Compare lines | 24 | Return contact kind and both segment indices, with separate coordinate equality and endpoint identity. | A single crossing Boolean or equating coincident endpoints with a junction. |
| 9 | Explore graph | 13 | Cache one bounded flood or component labeling per snapshot with an unresolved frontier. | Per-subject unbounded walks or calling a component isolated after reaching a gap. |
| 10 | Evaluate road | 10 | Prepare station and profile measurements in a road library. Return uncovered stations explicitly. | General extrapolation by default. OD08's outside roots belong only to that check. |

The 186-column figures are the supplied overlapping operation counts. The census gives no per-rule intersections or dependency sets. **Exclusive unlocks cannot be inferred.** In particular, a link helper alone cannot be credited with 77 completed rules. The supplied union of the ten contracts covers the recorded operations of 166 rules. The estimate of 105 short declarations assumes prepared inputs and all the helpers. This trial did not measure that estimate.

## Gaps with no census count

| Gap | Observed trial demand | Small change | Refuse |
|---|---|---|---|
| One output per occurrence or derived feature | QG18, AT11, LL02, JO32, OD27, LL10, JO08, KR08, AT14, AU03, QG09 use edge, triple, pair, link, node, component, sample or face subjects. Links already support a useful subset. | Let a prepared occurrence carry the source ID, index and marker through a finding. | A callback with arbitrary side effects that bypasses budgets and stable finding keys. |
| Numerical work outside the compiled subset | AT11, OD06, OD08, AU03 | Expose tested measurements of projected distance, integrated speed, stationary points and plane residual as library operations. | Loading arbitrary CPython packages from a compiled rule. |
| A severity chosen from the measurement | OS01 | Add one optional second threshold with its own severity to a limit. This alone completes the missing output on prepared footprints. | Two independent reports for a single severe overlap. |
| Whole-map topology with variable output | QG09 | A typed batch stage can return zero or more bounded faces, or failed coverage. Together with one subject per face this supplies the missing operation. | Running a fresh full union for each input polygon. |
| Mixed gap and finding in the example checker | OD27 | Compare the gap identities and multiplicities as well as the remaining findings after removing a column. | Weakening the missing-data test or turning the skipped target into a pass. |

The last table describes observations or design choices outside the ten marginal counts. No number out of 186 was supplied for them.

## Other lines that made the detours necessary

These are single-line probes compiled in disposable copies against this schema. A failed method lookup on a trial kind only establishes what that kind can call. The native area primitives also have different semantics. For example, `holds` includes the border and `near` is bounded by reach.

| Rule and line | Attempt | Result and fallback |
|---|---|---|
| [LL03, 14](rules/ll03.py#L14) | `others = sorted(query.others, key=lambda p: distance(q, p))` | The compiler rejects `key=`. Scan for the first minimum, then read Z. |
| [QG17, 12](rules/qg17.py#L12) | `found = query.spot.within(query.areas[0])` | No `within` on Vertex. Classify a point against each ring, distinguishing its boundary. |
| [OS05, 24](rules/os05.py#L24) | `if not site.covers(pitch.path):` | No whole-line `covers` on Region. Test the intervals cut by all ring intersections. |
| [OD06, 19](rules/od06.py#L19) | `n = curve.u.integral()` | No integration primitive on Cubic. Integrate the joint speed with chord and control-polygon bounds. |
| [JO08, 27](rules/jo08.py#L27) | `queue = {start}` | Sets are rejected as unordered. The list preserves order at the cost of linear membership tests. |
| [AU03, 25](rules/au03.py#L25) | `matrix = [0.0] * 9` | The compiler rejects list multiplication. A literal matrix and Jacobi rotations work. |
