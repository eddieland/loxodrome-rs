# A trial of 24 public map checks

**Four rules fit directly. Eighteen needed a detour. Two could not express the whole request.** All 24 have compiled Python rules and tests. The two limits are OS01's computed severity and QG09's extraction of bounded voids. A passing example for either one checks the part the rule can do.

Use this engine for a measurement on one feature or a known link. I would keep polygon overlay, plane fitting and map-wide graph analysis in a geometry or graph library. The rule should decide what to report from those results. At a fixed 1,000 stream nodes, changing disconnected pairs into a single chain cost the compiled check over three orders of magnitude in time.

* [Per-rule results and authoring time](#results)
* [What to add, in trial and census order](needs.md)
* [Engine and plain Python timings](performance.md) · [All samples](timings.csv)
* [Five rules I would rewrite](rewrites.md)
* [Schema](schema.toml) · [Python rules and trial settings](rules/) · [Independent checks](plain.py)

## Results

**Pass** means the documented rule and ordinary typed fields or links suffice. **Detour** means the examples pass with extra subjects, candidate indexes, hand-written geometry, numerical routines or a map traversal inside the rule. **Cannot** means part of the requested result has to live outside the rule. These ratings concern this checkout and these data contracts. They do not grade the original projects.

Lines count the formatted decorator and function including its documentation, excluding blank and comment-only lines. The second number counts distinct helper lines reached by that function, including [plan.py](plan.py). Shared helpers count once per calling rule. Fixtures, schema, TOML, importers and the independent implementation are excluded.

Minutes are **initial drafting time**, including examples and settings. I recorded UTC wall-clock boundaries for each draft, rounded to 0.01 min. The helpers' first drafts include their initial reading on their first rule. Some intervals include checks on earlier work. There is no per-rule allocation of shared setup, later debugging, verification, reporting or benchmarking. These are short agent runs, unsuitable for estimating a human's work.

| Rule | Result | Lines + helpers | Min | What was missing or required extra work |
|---|---|---:|---:|---|
| [JO15](rules/jo15.py) | Pass | 16 + 0 | 0.88 | Typed counts work. Parse malformed tags before loading. Only explicit absence of a direction defaults to zero. |
| [ID09](rules/id09.py) | Pass | 14 + 0 | 0.37 | Supply editor state, saved text and a point for the finding. An unknown base blocks even an empty edit. |
| [LL01](rules/ll01.py) | Pass | 9 + 0 | 0.78 | Ordered references and identity work. An unresolved reference blocks the stored path. |
| [KR01](rules/kr01.py) | Detour | 18 + 3 | 0.23 | Supply possible peers and numeric IDs. Count distinct text spellings and select one reporter by hand. |
| [QG18](rules/qg18.py) | Detour | 7 + 4 | 0.27 | One subject per edge. The importer owns closure and gaps. A second cutoff is in code. |
| [AT11](rules/at11.py) | Detour | 22 + 4 | 0.25 | One eligible triple per subject. Use cosine bounds and evaluate the five samples explicitly. |
| [LL02](rules/ll02.py) | Detour | 8 + 7 | 0.18 | Materialize triples and implement curvature, including the tiny-product branch. |
| [LL03](rules/ll03.py) | Detour | 16 + 4 | 0.25 | Scan a complete candidate list in XY, then read only the winning Z. No unrestricted top-k query. |
| [OI05](rules/oi05.py) | Detour | 23 + 17 | 0.32 | Inspect segment pairs to separate retrace, shared coordinates, parallelism and crossing. |
| [JO32](rules/jo32.py) | Detour | 21 + 10 | 0.25 | Supply unordered segment pairs and node IDs. Test two optional levels explicitly. |
| [QG16](rules/qg16.py) | Detour | 12 + 18 | 0.25 | Feature box selection and infinite-line distance have different domains. A finite nearest point will miss extensions. |
| [QG17](rules/qg17.py) | Detour | 13 + 38 | 0.30 | Supply validity, check every box hit, distinguish interior, hole and boundary. |
| [OS05](rules/os05.py) | Detour | 21 + 66 | 0.35 | Split each segment at ring crossings before testing coverage by one site. |
| [OS01](rules/os01.py#L20) | Cannot | 14 + 74 | 0.40 | The measured code distinguishes severe overlap. The report still says warning for both. |
| [OS21](rules/os21.py) | Detour | 20 + 4 | 0.57 | Supply a global reference index and local register candidates. Never consume a suggested entry. |
| [OD06](rules/od06.py) | Detour | 28 + 2 | 0.60 | Bound the integral by subdivision. Integration and the tolerance test are both author code. |
| [OD08](rules/od08.py) | Detour | 22 + 0 | 0.25 | Solve the derivative, including the linear and repeated-root cases. Retain the root at 3. |
| [OD27](rules/od27.py) | Detour | 10 + 4 | 0.45 | Use one judgment per link, four unrounded XY comparisons and a signed surplus to vary the required count. |
| [LL10](rules/ll10.py) | Pass | 12 + 0 | 0.58 | Ordered side and movement links suffice. Label the neighbor and stop at the first opposite result. |
| [JO08](rules/jo08.py) | Detour | 17 + 11 | 0.25 | Build incidence in both directions. Intersect two walks from each vertex and suppress duplicate reports. |
| [KR08](rules/kr08.py) | Detour | 17 + 0 | 0.23 | Walk from each road toward the seed. Bidirectionality makes this equivalent but repeats work. |
| [AT14](rules/at14.py) | Detour | 28 + 61 | 0.28 | Combine area, height intervals, traversal and one reporter per component. |
| [AU03](rules/au03.py) | Detour | 52 + 0 | 0.42 | Fit the plane by rotating a 3 × 3 matrix in the rule. No numerical library calls. |
| [QG09](rules/qg09.py#L11) | Cannot | 11 + 74 | 0.30 | Requires a union and enumeration of bounded faces before judging. The separate importer is excluded from LOC and timings. |

## Exact limits

* **OS01** at [line 20](rules/os01.py#L20) would need `return Measured(2).severity("error")`. In a disposable copy the compiler replied “Measured has no `severity`. It has: at(), show()”. Severity in TOML is fixed for this pair. A code of 1 means positive area, 2 means strictly over 10% of the smaller area. The code is observable in the report. A consumer would need to translate it.
* **QG09** at [line 11](rules/qg09.py#L11) must read an already enumerated face. The missing work is [the union on line 17 and subtraction on line 22](overlay.py#L17). A probe at the read, `gap = row.gap.union(row.masks)`, was rejected with “Region has no `union`”. This probes method availability only. The actual operation needs **all coverage polygons**. The [built-in measurements](../../schema/src/engine.toml) cannot return a collection of difference polygons, and one judgment cannot issue an arbitrary number of findings. [overlay.py](overlay.py) uses Shapely to prepare subjects. [Raw-map tests](test_maps.py) exercise that boundary including islands, failure and a complete empty input.

## Checks and results

All **194 native examples** passed in Python and in the compiled host. That includes all 72 supplied examples and 122 additional cases. The [independent implementation](plain.py) agreed on all 194 outcomes. Five further tests in [test_maps.py](test_maps.py) exercise real host reports. Running the 72 supplied inputs together produced 24 findings, 25 no-verdict records and no stopped rules. Both nodes of the unclassified stream lack incidence, accounting for the extra no-verdict record. Two deliberately unresolved links in LL01 and KR08 also trigger the expected host diagnostic.

## Run locally

Use the repository's pinned Rust toolchain, make, uv and Python 3.12 for the reference dependencies. Run from this directory. The hyphen in its name cannot appear in a Python import. [Makefile](Makefile) includes the repository's recipes so the compiler can resolve `from kinds import …` here.

```sh
cd trials/public-rules
make try rule=./rules/ll03.py
./check.sh
./benchmark.sh
```

The first command works without a map. The checks compile every file, run the engine's native examples, check Python, run the raw-map tests and compare every example with a separate implementation. The benchmark writes fresh CSVs under `target/`. The standalone [timer](timer/main.rs) links the unchanged Rust host, using the repository lockfile as the dependency starting point. All rules have `trial = true`. Read the `tried` section of host reports, including gaps and stopped rules.

## Input choices that affect the result

* Use [schema.toml](schema.toml) and [cases.py](cases.py) together. Missing fields or links are unknown. A declared nullable field set to null means known absence. A known empty list and an omitted list differ. A known empty search has no hits. A raw tag importer must convert invalid counts to omitted fields. Negative counts are rejected by the rule too. Fixme text is literal, including spaces.
* Use a single Cartesian metre frame within each neighborhood. The engine's map positions are quantized geographic coordinates. They are display anchors here. `Vertex` carries unrounded survey ordinates and a separate numeric identity. Positions are never a substitute for source IDs. No Z is synthesized. The 3D checks require Z, except for AT14's explicit ground default on a neighbor. Feature and link subjects without a natural location use a representative point. Examples often anchor that point at O.
* Emit consecutive edges or triples before filtering missing vertices. Keep the missing slot, break at it and never join across it. QG18 closes a ring only if the stored end is open. AT11 and LL02 mark the middle. AU03 uses one sample per custom line vertex. OD27 keeps a target row even if one ordinate is missing. The count uses the full link list. LL01 checks stored references in order, without a synthetic last pair. A path with an unresolved ID gets no verdict as a whole. This conservative choice loses usable pairs elsewhere on that path. OI05 treats a zero-length segment as collapsed.
* Candidate links are complete sets or conservative supersets, in stable source order. In LL03 the query owns slot one and the first tied other wins. OS21's two reverse lists cover the entire register and map by reference, even beyond 50 m. Local lists need only include every possible hit. OS21 and LL03 keep the first tied candidate. Supply validity and hole rings for polygons. One permission polygon must cover a whole void. Every site and mask is considered separately.
* Split out classified stream edges in storage order. Unclassified ways contribute no arcs. The missing example omits their incidence. A bidirectional road network supplies all incident ways for each node. Every building has symmetric candidate links. The smallest source number reports each floating or cyclic component once. A missing minimum disqualifies a seed and defaults to ground only when reached as a neighbor.
* The limit in each TOML can express one comparison. The integer length limits use floor for strict lower cutoffs and ceil for strict upper cutoffs to preserve the inequality at a whole micrometre. Other gates are literal benchmark constants. The manual floating-point predicates and quadrature are trial implementations. Near degeneracy, near a threshold within the integration error or on very large components, use a robust external calculation. No claim of general overlay robustness follows from these fixtures.

## Two fresh authors

Each received two descriptions, the public guide and examples, and no engine implementation or external source. They wrote their own schema fragments and examples. Their waits overlap, including about four minutes for the initial build.

* **Fields** wrote JO15 and ID09. An integer coordinate list needed a float-pair annotation or float literals. A geometry-free ID09 failed with “7 has no place, so say where the finding points”. Adding a representative point solved that. The first drafts took 53 and 22 seconds. The author estimated 1.1 and 0.8 active minutes including corrections. I later added explicit creation and negative-count gates plus regression examples.
* **Links** wrote LL01 and LL10. The first import from the repository root left the generated module untyped. Running from this directory fixed both authors' imports. A path can point at its repeated reference. A lateral link needs a separate record to preserve order across adjacency and lane changes. The first drafts took 47 and 35 seconds, about one active minute each with review. The helper checked a small combined map as well.

There was also a test-tool limit. A seam with one incomplete target and one bad target really has both a gap and a finding. The Python example passed. The extra unknown-column check in [lox-try](../../host/src/bin/lox-try.rs#L271) removed the finding, kept the original gap and reported “if nobody knows vertex.x_m, it passes”. The [compiled map test](test_maps.py) preserves both expectations and also checks that deleting every X still produces no verdict.

## Sources of ideas

The supplied census descriptions were the sole source of these checks. I did not retrieve the original implementations. Project and license names below are as supplied. Ten projects are named in the 24 entries. The other two projects in the wider census were not identified.

| Project | License | Ideas |
|---|---|---|
| JOSM | GPL-2.0-or-later | JO15, JO32, JO08 |
| iD | ISC | ID09 |
| Lanelet2 | BSD-3-Clause | LL01, LL02, LL03, LL10 |
| KeepRight | GPL-2.0-only | KR01, KR08 |
| QGIS | GPL-2.0-or-later | QG18, QG16, QG17, QG09 |
| Atlas Checks | BSD-3-Clause | AT11, AT14 |
| OSM Inspector | GPL-3.0-or-later | OI05 |
| Osmose | GPL-3.0-or-later | OS05, OS01, OS21 |
| ASAM QC OpenDRIVE | MPL-2.0 | OD06, OD08, OD27 |
| Autoware | Apache-2.0 | AU03 |
