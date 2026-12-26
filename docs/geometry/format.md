# A property holds a geometry

A thing has identity. A geometry is a value, just like a length. It has a type, positions and structure. No id, link target or implicit row of its own. A notice can have none. A bed holds `soil`. A door holds `outline` and `handle`. Use **geometry** when there is one obvious shape. It is searchable, matches table usage and says what the value is. A particular role like `handle` is better when there are several. A property named `at` has no special meaning in the new format.

See the [author page](write.md) for the working subset, the [actual schema](../../tests/garden/schema.toml) and [rows](../../tests/garden/park.json). In the published syntax let a new kind omit `is` entirely. The prototype uses `is = "none"` so the old printer generates a Thing. Keep inheritance of kinds separate from the type of each property.

## Shape grammar

For the complete proposal apply the [three survey types](validation.md) uniformly to each family. The plan is a nonempty finite value. `V` is a vertex with two or three coordinates determined by the property, never by inspecting the first row.

| Family | JSON under the property | Further promises |
| --- | --- | --- |
| `point` | `V` | One position |
| `line` | `[V,V,…]` | Ordered, at least two distinct XY positions. Remove or diagnose zero-length steps for operations that need a tangent. |
| `polygon` | `{"shell":ring,"holes":[ring,…]}` | Each ring lists at least three distinct corners. Close implicitly. Reject an explicit repeat at the end. |
| `multi_point` | `[V,…]` | Nonempty. Preserve vertex order and duplicate observations. |
| `multi_line` | `[line,…]` | At least one independent line. No join between parts. |
| `multi_polygon` | `[polygon,…]` | Disjoint interiors, reject touching parts initially, allow an island in a hole. |

A ring has positive absolute area, no overlaps, self-touch or self-crossing. All holes are strictly inside their own shell, with boundaries disjoint from it and one another. Reject nested holes. Check edge intersection as well as a witness point per connected ring. A hole can leave a concave shell even with all its corners inside. Both windings work. Preserve start and order on import. Test topology **after** quantization. Cap total rings, vertices, offset depth and computational work before allocating or doing pairwise tests.

No heterogeneous or recursive collection at first. There is no common meaning of start, along, fill or elevation, and a mixed column defeats a simple type check. Use named properties for fixed roles, links to typed park things for a varying set, and a multi for several parts of one role. Reject a GeometryCollection explicitly, including a collection of one. An importer may offer an explicit, recorded grouping operation. Silently keeping just its first member loses data.

## Five rows, four spellings

Run `node docs/geometry/rows.mjs`. [The program](rows.mjs) prints **every** compact UTF-8 row, with the same id and vertices in each column. Counts include braces, id and property names. No common map envelope, schema, compression or line endings. The GeoJSON column holds a GeoJSON geometry object with `type` and `coordinates` in the row, without Feature wrapping. For this ramp alone the height reference is ellipsoidal, so the third ordinates in meters have the same meaning.

| Park thing | Current `at` | GeoJSON | Typed grid | Named grid vertices |
| --- | ---: | ---: | ---: | ---: |
| Post | 33 | 75 | 37 | 59 |
| Ramp with three heights | 83 | 124 | 74 | 152 |
| Lawn with one ring | 60 | 115 | 87 | 175 |
| Bed around pond | impossible | 206 | 143 | 319 |
| Walk in two parts | impossible | 113 | 66 | 154 |
| First three | 176 | 314 | 198 | 386 |
| All five | impossible | 633 | 407 | 859 |

For example, the four versions of the post are

```json
{"id":"post","at":[[8000,12000]]}
{"id":"post","geometry":{"type":"Point","coordinates":[0.000012,0.000008]}}
{"id":"post","geometry":[12000,8000]}
{"id":"post","geometry":{"lon_ndeg":12000,"lat_ndeg":8000}}
```

These are small examples near the origin. Magnitude, number formatting and compression matter. A repeated key compresses well. Size alone would choose the old lawn and lose the bed.

| Form | Axis or height mistake | Closure and holes | Exactness |
| --- | --- | --- | --- |
| Current | Latitude first differs from GIS. Parallel heights can drift on vertex edits. | The engine closes an area. A second ring or part cannot be expressed. | Whole nanodegrees, whole mm in main. |
| GeoJSON | Familiar XY, Z in meters. Easy to paste foreign units or silently exchange two legal numbers. | Explicit closure is easy to omit. Require matching first and last position including Z. First ring outside, rest holes. Check containment separately. | Decimal degrees are portable, parsed binary floats can move a tie. |
| **Typed grid** | XY everywhere new. Z stays on its vertex. Small pairs still swappable and wrong units can look plausible. | Shell and holes named, closure by construction. Validate containment. Extra array level distinguishes parts. | Integers on the wire and inside. |
| Named vertices | Axis and unit visible at each corner. Values can still be assigned to the wrong key. | Same rules as typed grid. | Equally exact. Larger, useful for diagnostics or editing tools. |

A swap can be proved implausible if y exceeds 90° but x is in latitude range and the reversed pair fits. Diagnose with property, part, vertex, order and unit. The sketch does this. A declared park bounding box can spot more, or a reader can preview both extents. Both coordinates can fit both ranges and both extents. Never silently flip, or reject a legal pair on a heuristic. A topological test cannot settle orientation. See [coordinate systems](coordinates.md).

## Conversion contract

* New native rows take whole JSON integer tokens only. Reject strings, booleans, fractions, exponent spellings and out-of-range values. Use the original JSON when token spelling matters. A host which has already parsed `1.0` into the integer 1 cannot recover that distinction. Longitude in [−180,180) and latitude in [−90,90] times 10⁹, longitude zero at a pole. The engine stores signed 64-bit integers. No repeated roundoff on edits. Plan coordinates on a flat map would be whole counts of its linear unit.
* Height units `m`, `mm` and `um` multiply by 1,000,000, 1,000 and 1 with checked arithmetic. Keep the [finer branch](integration.md) domain [−2,147,483,648,000, 2,147,483,647,000] µm. A submillimeter observation can be written as `900001` in `um`. A scalar whole count has magnitude below 2⁵³. These bounds make integer transport through JS and the current binary64 interface exact. For fractional source Z accept only grid-exact input in strict mode, checking scale and division back at the source precision. Any rounding by an importer must be explicit. Interpolating along a segment produces a measurement, not an observed whole vertex.
* For external XY doubles use finite in-range degrees, multiply by 10⁹ in binary64 and round nearest, ties away from zero in every reader. Canonicalize rounded +180° to −180° and pole longitude to zero. Define the tie on the scaled binary value. Decimal-aware readers can instead parse a decimal as a rational and declare that normalization. Those policies can differ near half a grid step. Record the policy. Reject loss in an exact-only path. Recheck ring and line validity on the resulting grid. Equality of stored vertices does not imply exactness of a projected distance or a bearing.
* A partial survey writes a third slot at every vertex. `null` means absent, including an entire run of nulls. Zero is a value. The sketch tolerates a missing third slot too. A complete survey with a missing or bad ordinate fails its Z check, preserving readable XY. A fourth coordinate or Z on a flat property is a shape error. No second property is consumed.

## Bring columns straight to the same builder

Use flat coordinate buffers, optional Z and validity, plus offsets from row to polygons, polygon to rings and ring to vertices. Lines and multipoints omit the unneeded levels. Point needs no offsets. Validate offsets, limits, slice bases and validity before consuming data, including empty and null children. Keep row ids and property numbers throughout. A retained validity bitmap on an optional child differs from a null row or a null coordinate pair.

**GeoArrow** carries type and dimensions in the extension and storage. Read separated x,y[,z] or interleaved fixed-size coordinates with named dimension metadata. Lists wrap points once for lines and multipoints, twice for polygons and multilines, three times for multipolygons. Keep successive offsets, including across chunks. A nullable z child can encode partial surveys under a declared convention. All-valid XYZ can satisfy Z or be viewed as XY explicitly. XY cannot prove Z. Require unambiguous CRS, Z unit and datum. Validate closed external rings in source precision before dropping the duplicate.

**WKB** gives byte order and type at the start of every geometry, including children of a multi. Codes 1 through 6 cover these families. A polygon carries ring count and vertex counts, a multi has complete child geometries. Check child kind, lengths against remaining bytes, counts, depth, dimensional consistency, finite ordinates and exhaustion. Recognize ISO +1000 Z and, if supported explicitly, EWKB Z and SRID flags. Reject M, ZM, unknown flags, conflicting SRID or mixed dimensions. WKB alone supplies no reliable unit or vertical reference and has no portable per-vertex null. Require metadata and refuse NaN as a fabricated null. GeoJSON has the same portability problem for partial Z. Never export missing heights as zero.

The [table sketch](../../loxodrome/src/loxodrome/ext/_arrow.py) actually reads XY Polygon and MultiLineString from separated GeoArrow lists or binary WKB directly into [typed columns](../../python/src/columns.rs). It copies through Python lists. There is no JSON or Shapely conversion. [Tests](../../tests/test_geometry.py) compare both measurements with the JSON input, exercise opposite child endianness and reject open rings. Other named column families, Z, local plans, zero-copy, per-row recovery from a bad binary record and writing them back are future work.
