# Put geometry in the schema

**My recommendation for the first release** is to let the schema name a geometry just as it names a quantity. Recommend `geometry`. Use names such as `outline` and `handle` when the role matters. A single shape is automatically primary. With several, mark exactly one. Use it for proximity, piece ownership and the default pin. A notice needs no shape.

**Merge the slide case first.** Keep the old reader intact. Give new layouts an explicit coordinate system, XY order, integer grid, named required properties and a versioned geometry handle. A park slide’s `line_z` requires a unit, a datum and a height at every vertex. A missing height creates a schema finding. The length rule still judges the plan. The drop rule returns a gap citing that finding. Require this case to work in all three hosts with enforced read dependencies before releasing it. Merge that slice on top of the shared row recovery work. Keep this broader sketch experimental.

**What the experiment established.** [The report](report.json) agrees in Python, native and WebAssembly. It also covers a bed around a pond, two stretches of walk, a door with two geometries, a missing sill and an unreadable spur. A reasoned exception changes severity without creating a pass. The current allocation and handle scheme costs about twice as much to load simple named lines and roughly five times as much to read their lengths as main. Replace it before freezing the interface.

**Next** add point and polygon views, holes, multiple properties and homogeneous parts over flat buffers. Complete the direct column readers, declared and observed dependency checks, spatial indexing and checked delivery together. Keep the special meaning of `at` confined to old schemas. A local plan and [`local_meters`](write.md#i-want-to-work-in-meters) can follow once coordinate, vertical and pin conventions are fixed.

**I would leave out** recursive collections, automatic reprojection, guessed axes, parallel height arrays, implicit 3D distances and a general constraint language. No map-wide origin for a rule.

**What I doubt most** is how many survey types authors will want. A rolling survey strongly favors one stable id and optional samples. Use that when missing heights are legitimate. Use separate kinds when completeness is a promise. Keep numeric heights plain inside a verified view. A hand-written list of reads alone is too weak to guarantee that.

[Write a schema](write.md) · [Compare rows and imports](format.md) · [Check operations](operations.md) · [Read validation and rule types](validation.md) · [Choose coordinates and local meters](coordinates.md) · [Run, measure and integrate](integration.md)
