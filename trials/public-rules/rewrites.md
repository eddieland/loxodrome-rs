# Five rules I would rewrite

I picked these for hidden input work, fragile mathematics, repeated computation or lost information. The left column quotes the implementation, sometimes with intervening lines elided. The right column is **proposed Python**, with a batch operation where necessary. None of those proposed calls was added to the engine.

## 1. QG09 hides the hardest step

| [Written](rules/qg09.py#L11) and [prepared separately](overlay.py#L17) | What I wanted |
|---|---|
| <pre>merged = union_all(inputs)<br>…<br>voids = union_all(holes).difference(merged)<br>…<br>gap = row.gap<br>size = area_m2(gap)<br>if size &lt; 0.01 or size &gt; 5:<br>    return Measured.nothing()<br>for mask in row.masks:<br>    if overlap(mask, gap) &gt;= size:<br>        return Measured(0)<br>return Measured(1)</pre> | <pre>land = union(polygons, require_complete=True)<br>for gap in land.bounded_voids(adjoining=True):<br>    if 0.01 &lt;= gap.area_m2 &lt;= 5:<br>        if not any(m.covers(gap) for m in masks):<br>            yield finding(gap)</pre> |

A rule about gaps has to see a gap before it can run. A missing input or a failed overlay must stop the batch with unknown coverage. A successful union with no voids produces zero subjects. A test on prepared faces alone would miss this distinction. Run this in a topology pipeline.

## 2. OS01 throws away severity

| [Written](rules/os01.py#L16) | What I wanted |
|---|---|
| <pre>common = overlap(a, b)<br>if common &lt;= 0:<br>    return Measured(0)<br>if 10 * common &gt; min(area_m2(a), area_m2(b)):<br>    return Measured(2)<br>return Measured(1)</pre> | <pre>common = a.intersection(b).area_m2<br>smaller = min(a.area_m2, b.area_m2)<br>if common &gt; 0:<br>    severe = common &gt; 0.1 * smaller<br>    return finding(pair, area_m2=common,<br>                   severity="error" if severe else "warning")</pre> |

Both columns assume the layer and validity gates. The left column also hides [a vertical sweep](plan.py#L125). It integrates the lengths of intersecting vertical intervals between every pair of consecutive vertex or crossing stations. That is a lot of numerical code to maintain for a single area comparison. A severity threshold would preserve one finding per pair.

## 3. AU03 asks the author to maintain an eigensolver

| [Written](rules/au03.py#L25) | What I wanted |
|---|---|
| <pre>matrix = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]<br>…<br>for _sweep in range(12):<br>    for a, b in ((0, 1), (0, 2), (1, 2)):<br>        off = matrix[3 * a + b]<br>        …<br>        offset[a] = cos * da - sin * db<br>        offset[b] = sin * da + cos * db<br>…<br>return Measured(ceil(abs(offset[least]) * 1_000_000))</pre> | <pre>if lane.planar or lane.custom is None:<br>    return unknown("no 3D custom line")<br>plane = fit_plane(lane.boundary, normal="least_variance")<br>for sample in lane.custom:<br>    if abs(plane.signed_distance_m(sample)) &gt; 0.1:<br>        yield finding(sample)</pre> |

Jacobi rotations carry the displacement into the eigenbasis, so the coordinate on the least-variance axis is the required projection. Twelve sweeps for this small matrix passed the trials. They give no convergence diagnostic. A boundary with no unique normal needs a policy. I would fit and validate the plane once per lane in a numerical library.

## 4. JO08 repeats almost the whole graph

| [Written](rules/jo08.py#L14) | What I wanted |
|---|---|
| <pre>forward = _reach(start, True)<br>backward = _reach(start, False)<br>count = 0<br>for point in forward:<br>    if point in backward:<br>        if point.node &lt; start.node:<br>            return Measured.nothing()<br>        point.name_in_finding()<br>        count += 1<br>return Measured(count)</pre> | <pre>flow = directed_edges(classified_streams, order="stored")<br>for component in strong_components(flow, on_gap="unknown"):<br>    if len(component.ids) &gt;= 2:<br>        yield finding(min(component.ids),<br>                      members=component.ids)</pre> |

The intersection of the forward and reverse reachable sets is exactly the strong component. Finding it again at every node is wasteful. The compiler also rejects `queue = {start}` at [line 27](rules/jo08.py#L27) because sets have no order. Faster membership alone would leave the repeated walks. Compute components once.

## 5. AT14 combines two expensive mistakes

| [Written](rules/at14.py#L24) | What I wanted |
|---|---|
| <pre>for other in part.neighbors:<br>    if other in queue:<br>        continue<br>    floor = other.base_m<br>    bottom = 0.0 if floor is None else floor<br>    if part.top_m &lt; bottom or other.top_m &lt; base:<br>        continue<br>    if overlap(part.footprint, other.footprint) &gt; 0:<br>        if bottom &lt;= 0 or other.node &lt; seed.node:<br>            return Measured(0)<br>        queue.append(other)</pre> | <pre>parts = building_parts(default_neighbor_base_m=0)<br>edges = parts.overlaps(xy="interiors", z="closed")<br>for group in components(edges, include_isolates=True):<br>    if group.has_positive_tagged_seed():<br>        if group.min_base_m &gt; 0:<br>            yield finding(group.first_id)</pre> |

The seed gate runs before the walk. Missing minimum on the seed means no verdict, while a missing neighbor minimum means ground. The written code computes full intersection areas to answer a yes/no question, then repeats the work from other seeds. Generate each interior-contact edge once, apply the closed height test and label components. A point or border touch in plan must never supply support.
