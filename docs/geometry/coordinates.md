# Which plane are we judging in?

For meters in a rule, start with [`local_meters`, the slide rule and timings](#a-ruler-at-the-slide-exit) below.

**Require agreement at the door.** In the new format the schema chooses exactly one horizontal frame for the map. The map declares its own, independently. Include it even on an empty map and on an edit. Carry it into the layout digest, pieces, cached readings and the report. The experiment implements the first case below. The second is a proposed extension.

```toml
crs = "OGC:CRS84"
```

```json
{"crs":"OGC:CRS84","post":[{"id":"P","geometry":[12000,8000]}]}
```

That means WGS84 with **x then y**, longitude then latitude. The JSON grid counts billionths of a degree. Tables use the same axes in degrees. Write and read messages as “post P, geometry, vertex 0, longitude 12000 ndeg, latitude 8000 ndeg”. A pin is a named object with `lon_ndeg` and `lat_ndeg`. Object key order has no significance. Use this order in every new positional API too. Preserve existing named fields and old function signatures.

Reserve an object form for a named local frame. Both files could carry this entire value.

```toml
crs = { flat = "park.shed.floor.v1", unit = "mm", x = "along the long wall toward the door", y = "left looking along +x", origin = "brass stud A" }
```

Use perpendicular equal-scale axes, +y to the left of +x, fixed origin and linear units with exact integer micrometer factors. This is an author-defined Cartesian space only. Projected survey input must be converted by the reader. No shear, axis inference or arbitrary projection programs. The name is an immutable, versioned definition in this project. Compare the resolved fields including axis order, unit and origin after parsing. Reject extra or contradictory definitions. Sharing only a name is unsafe if the park moves the stud. A future registry could let a map cite the resolved definition's identifier and digest. Keep display labels separate.

## One gate before any judgement

Reject a missing, unknown or different frame before mutating the map or scheduling any rule. For example, “The map gives park.shed.floor.v1 and the schema requires OGC:CRS84 (longitude then latitude).” Or “The map gives no readable crs and the schema requires OGC:CRS84 (longitude then latitude).” One error, no findings, no partial report implying coverage. A bad vertex in an agreed system is a local schema finding. Invalid schema declarations fail when printing the layout.

For tables require metadata or an explicit reader argument per spatial source. Check every column, even empty chunks. An argument cannot override conflicting metadata. Reconcile extension, GeoParquet, table and schema. Legacy defaults such as an absent GeoParquet CRS must turn into a **declared** source frame at the adapter, with provenance, or be refused in strict mode. `EPSG:4326` can specify latitude first. Require an explicit XY binding when accepting that authority name. A string comparison or blindly treating all 4326 inputs as XY is insufficient.

**No conversion inside the engine.** A reader can explicitly transform and write a new map in the schema frame. For example use PROJ through Python with an explicit XY convention, known units, area of use and available grids, disable ballpark fallbacks, check finite output and then quantize once. Require a separate vertical operation for changing height datum. Pass a provenance record with the normalized input. Include it verbatim in the report, for example

```json
{"crs":"OGC:CRS84","sources":[{"column":"post.geometry","source":"EPSG:4326","source_axes":"latitude,longitude","target":"OGC:CRS84","operation":"swap axes","vertical":"unchanged","rounding":"nearest ndeg, ties away from zero"}]}
```

For an actual projection record reader and PROJ versions, selected operation, grid ids and revisions, epoch when relevant, stated accuracy and any refused rows. Record identity too. Normalization must precede partitioning. Pin or store normalized grid data so every host sees identical vertices. The sketch only checks the JSON header and uses the existing table CRS checks. It has no transform, provenance field or local backend.

## What changes with the system

| Question | Geographic | Park floor |
| --- | --- | --- |
| Storage and computation | Exact signed grid, WGS84 earth-centred coordinates for indexing, local east/north projection rounded to the existing integer plane for predicates. Heights never perturb the projection. | Whole x,y counts in the declared unit. Checked multiplication to signed micrometers. Use a bounded domain and wide checked products and sums, including squared distances, intersections and area. Use XY directly for predicates, boxes and cuts. |
| Distance and reach | Today a point pair beyond 20 km gets an earth chord, **not surface distance**. Keep that in legacy. For a new metric promise restrict local distance, bearing and line operations to the supported neighbourhood. Reject an oversized input shape at reading, a literal excessive search radius at build and return an explicit out-of-domain gap for a remote pair discovered by links. No silent change to a geodesic. Keep segment lengths as current small chords. | Euclidean throughout, even beyond 20 km within numeric bounds. No geographic extent limit. Keep an independent declared search radius and resource budget. Clip or reject an excessive query explicitly, never return a partial candidate list as complete. |
| Direction | Clockwise from local true north. At a pole require longitude zero and decline north-dependent answers there unless a reference meridian is explicit. A direction between coincident positions is undefined. | Clockwise from +y toward +x, called grid direction. No true north, latitude, longitude, compass bearing or Earth-only measurement. Reject such a rule for this layout when built. A future surveyed north offset needs explicit semantics. |
| Seams | Accept nearby vertices across ±180°. Normalize imported +180° to −180°. Use space or split wrapped boxes, never interpolate raw longitude across the world. Canonical pole longitude and one owner at the seam. | No poles, wrapping or seam. Negative coordinates use floor division for piece ownership. |
| Pin and examples | Use named geographic pins on a map. Keep the four current Earth placements of the same east/north drawing, with rotations unless north matters. | Use `{"x_um":12000,"y_um":8000}` under the report frame and a plan viewer. No invented Earth pin. Draw at the origin and three translated, quarter-turned sites on the grid for invariance tests. Keep axes fixed for direction-sensitive rules and use just the stipulated site for absolute location tests. |

A 20 km threshold for a single pair differs from the present 20 km input bound measured **from the first vertex** of a drawing. Two ends of such a drawing may be farther apart. Specify the limit per operation, retain the existing line segment policy on old maps and test the two extremes before promising new tolerances. The prototype preserves current distance behavior.

## Vertical identity belongs to the type

Every Z-bearing declaration including a partial one names a unit and a datum. For example `datum = "park-bench-1"` means a single surveyed horizontal reference through a particular mark, positive up. Other possible names denote the WGS84 ellipsoid, a named geoid or tidal realization with version, or the shed finished floor. “Sea level” alone and a different ground surface at each post are inadequate. A height above the ground at that post can be a separate clearance quantity. Ellipsoidal and gravity-related heights can differ by roughly 100 m. A common millimeter unit cannot fix it.

Bind each column to the schema datum in the native format. For imported Z require a matching source assertion for each column, or a documented prior conversion. Refuse an unresolved vertical frame for that survey. Preserve a separately readable plan. Keep one datum per comparable group. Check named height comparisons at build, or require one common Z datum per layout until this is enforceable. Once authors subtract **bare numbers**, no ordinary Python, Rust or TypeScript type checker can recover their datums. The sketch requires the datum string and digests it but cannot police that arithmetic.

## The case against

A signs-only inventory needs no plane. Requiring a second copy of a frame on every tiny edit is friction and will invite boilerplate. A matching header can lie. Requiring a single frame makes a shed survey and its outdoor approach awkward in one file. Start strict for a new spatial layout, allow a future explicit nonspatial layout, let a session bind edits to its checked frame, and keep separate maps for genuinely different planes. Never guess a frame from values.

Before publication settle the explicit version boundary, XY order, frame declaration and equality, vertical identity, grid, pin variants and capability checks. Leave room for provenance now. A flat backend, named frame registry, PROJ adapter and an explicitly named long-distance operation can arrive later under new capabilities. They need no reinterpretation of an existing map or compiled rule. A new coordinate interpretation of the same layout would.

## A ruler at the slide exit

**Offer local calculations later, starting with ahead and left.** One operation should return both lengths, and one inverse should let a rule put a pin where it measured. Do not expose the engine’s implicit working plane as a global coordinate system. It can move for a remote query. A named calculation frame is a temporary value with a particular origin, axes and domain. It never changes how built-in distances are calculated.

### A park rule worth trying

At each slide exit keep the lane ahead clear of low lights. For a linked light within the first 2 m and 600 mm either side of the centreline, require at least 2.2 m of **local vertical clearance above the exit tangent plane**. Pin a shortfall on the lane centreline opposite the light. Use a Z line and a Z point surveyed against the WGS84 ellipsoid. In this rule the footprint is measured in plan and vertical clearance is a separate component. A height above the path surface would be a different requirement.

Today `left_of` gives a signed offset to a straight chord. Getting signed travel, a tangent at the end of a curved slide, the local vertical component and the inverse pin in the *same* frame is awkward. A nearest point on the slide clamps to the exit. Extending that edge and asking about up requires information today’s words do not expose.

Proposed syntax only. Each example measures **shortfall**, with a maximum of zero. Zero outside the lane is defined by this particular rule. Missing required survey data prevents the call. `local_meters(exit, along=line)` uses the last nonzero edge, positive ahead and left. `plan` uses the unraised positions. `up` uses the actual raised positions. `on_axis` builds a frame-bound point with zero lateral displacement.

```python
def clearance(slide: Slide, light: Light) -> Measured:
    lane = local_meters(slide.geometry.end(), along=slide.geometry)
    bulb = light.geometry.place()
    p = lane.plan(bulb)
    if p.ahead < mm(0) or p.ahead > mm(2000) or abs(p.left) > mm(600):
        return Measured(mm(0))
    short = max(mm(0), mm(2200) - lane.up(bulb))
    return Measured(short).at(lane.pin(lane.on_axis(p.ahead)))
```

```rust
fn clearance(slide: Slide, light: Light) -> Judged<Length> {
    with_local_meters(slide.geometry().end(), along(slide.geometry()), |lane| {
        let bulb = light.geometry().place();
        let p = lane.plan(bulb)?;
        if p.ahead < mm(0) || p.ahead > mm(2000) || p.left.abs() > mm(600) {
            return Ok(measured(mm(0)));
        }
        let short = (mm(2200) - lane.up(bulb)?).max(mm(0));
        Ok(measured(short).at(lane.pin(lane.on_axis(p.ahead))?))
    })
}
```

```typescript
function clearance(slide: Slide, light: Light): Measured {
  return withLocalMeters(slide.geometry.end(), { along: slide.geometry }, lane => {
    const bulb = light.geometry.place();
    const p = lane.plan(bulb);
    if (p.ahead.lt(mm(0)) || p.ahead.gt(mm(2000)) || p.left.abs().gt(mm(600))) {
      return measured(mm(0));
    }
    const short = mm(2200).minus(lane.up(bulb)).max(mm(0));
    return measured(short).at(lane.pin(lane.onAxis(p.ahead)));
  });
}
```

The proposed Rust `?` propagates frame domain and inverse failures. Reading a surveyed vertex’s own `height_um()` still has no `?`. An alternative lowering would propagate the domain gap at the import, as for a blocked read. Never let “out of frame” turn into a measured zero.

[The kernel probe](../../engine/examples/frame_cost.rs) uses an exit at 45° N, 3° E. The last edge runs 3 m east, 4 m north. A bulb 0.8 m east and 1.4 m north is 1.6 m ahead and 0.2 m left. Place the pin 0.96 m east and 1.28 m north. At ellipsoidal heights 10 m and 12 m, shortfall rounds to 200 mm. These are invented observations.

### Semantics to settle before adding a word

1. `local_meters(place)` uses the ellipsoid normal, east and true north at that origin. `local_meters(thing)` uses its primary anchor. Require a specific place for ambiguous roles. `local_meters(station, along=line)` uses the point at a station on one ordered line. For a place off the line first request the nearest station explicitly, with the usual tie break. Choose the outgoing tangent at a bend, last incoming edge at the end. Reject an unordered multi, point or polygon at build. An entirely collapsed tangent, a pole for true north, unsupported inverse or out-of-range operand gives a domain gap. On a flat map allow grid axes and along, with no promise of geographic north.
2. Establish the axes once. For unit tangent (a,b) in east and north, ahead = aE + bN and left = −bE + aN. Invert by transpose. Project every vertex of a shape through the same frame, preserving offsets, holes and ids of source vertices. Return a view or bounded iterator, with components in Length and arithmetic such as dot, translate and compare. Round only at the specified grid boundaries. A plan pin uses the inverse on the reference surface. Round to the map grid, reproject and verify tolerance, or return a gap. Retain an original place handle for an unchanged point. A computed plan pin has no survey height. The example-drawing inverse is a prototype, with its own latitude limit, not a general certified inverse.
3. A frame can originate only from this judgement's subject or a place derived from a declared reachable thing, including a selected link or nearby candidate. Carry source and dependency provenance. Never derive axes from table order, piece bounds, first fetched row, global centroid or a subset of vertices. Include every consulted shape and full line in the piece manifest, enforce search reach from the original subject and record invalidation dependencies. Changing frames gives no extra reach. The same grid, rounding, tie rules and pinned math in each host give the same result under cutting. Test the rule whole and split at the exit, with the bulb in another piece, reversed visits and a lost link. A missing dependency means a gap.
4. A `Frame<F>` makes `Point<F>`, `Vector<F>` and signed axis lengths carrying F. Subtract two points in F, translate by a vector in F, compare components to ordinary length limits. A bearing label, a CRS type or a lifetime shared by two handles is insufficient. Give each construction a fresh identity. In Rust use a higher-ranked callback with an invariant private lifetime brand, in TS a generic callback with an opaque invariant token under strict checking. Reject escapes and mixing, even between two north frames. Python and the engine also compare unforgeable per-call frame handles before arithmetic or pinning. Say “The light belongs to the gate frame and the pin needs the slide exit frame.” Keep coordinates branded until explicit conversion to scalar lengths. Arithmetic after stripping the brand, Python reflection, unchecked casts and arbitrary modules cannot be statically protected. A runtime check remains necessary. Scoped generics add real complexity to the restricted rule compilers. A single opaque frame and checked operations are a better first experiment.
5. Expose `up` only for two complete 3D positions in a compatible vertical frame. For ellipsoidal height h, raised Cartesian position is ECEF on the ellipsoid plus h times its unit normal. Up is the dot product of the raised difference with the **origin** normal. For full ENU, dot that same difference with all three basis vectors. Full east and north can differ slightly from the ordinary plan when altitude changes. Keep `plan` explicitly independent of h. A true 3D inverse converts raised Cartesian coordinates back to geodetic coordinates and height. A sea-level or floor datum needs a known separation model for Earth ENU. Refuse that operation without prior normalization. An explicitly Cartesian floor can define local up by height difference in a common linear frame.

**Up is not height.** For equal zero ellipsoidal heights at surface distance s, the second point is about s²/(2R) below the first tangent plane. For s = 1,000 m this is about 78 mm. [Offline check](scale.py) moves a point by WGS84 geodesic and takes the Cartesian dot product. At latitudes 0°, 45° and 80°, going north and east, the six drops are 7.814–7.892 cm. At 20 km the effect is about 31 m. A slope from survey elevations must use those elevations, never tangent up by accident.

### Kernel cost

Run `cargo run -q --locked --release -p loxodrome-engine --example frame_cost`. Two runs on a Xeon Platinum 8573C, median of 11 batches of 200,000 operations per row, native optimized build, black-box inputs and outputs. Nanoseconds per operation, rounded.

| Existing kernel | ns | Proposed work using existing kernels | ns |
| --- | ---: | --- | ---: |
| Local distance | 17–18 | Construct horizontal frame | 36–37 |
| Direction from two places | 74–82 | Last-edge axis from known endpoints | 8–10 |
| Signed `left_of` | 33–35 | Project one cached Cartesian point to XY | 7–8 |
| Example drawing inverse | 352–355 | Cached XY plus rotation to ahead and left | 16–17 |
| | | Raise one vertex from a known ellipsoid height | 19 |
| | | Up from cached raised coordinates and origin normal | 3–4 |
| | | Combined lane test with cached axes and raised point, excluding pin | 21 |

These are kernel timings, without host calls, type wrappers, link resolution, searching for a tangent, memory allocation for shapes or reporting. Setup and elevation matter on a single light. Reuse the frame and projected buffers and compute the inverse only for a pin that will be shown. Meter each projection, charge shapes per vertex and cap retained frames. Separate Python or Wasm calls for each component could cost more than the arithmetic. A specialized lane test would be simpler to bound if only this one rule used frames.

**Before first publication**, settle XY and vertical meaning, ground versus local plan, capability and version checks, piece provenance and the pin representation. All frame constructors, vector types, inverses and full ENU can wait. Adding versioned words later is cheaper than trying to take back a public pair of unlabelled numbers.
