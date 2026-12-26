# Give a park thing a geometry

This page describes the experimental reader on `design/geometry`.

## I want to work in meters

The proposed rule helper is **`local_meters`**. Put the origin at the end of the park slide and measure toward the exit.

```python
lane = local_meters(slide.geometry.end(), along=slide.geometry)
ahead = lane.plan(light.geometry.place()).ahead
```

Omit `along` for east and north. The result is a Length. This [local frame API](coordinates.md#a-ruler-at-the-slide-exit) is a design example. The sketch already measures lengths and distances. Convert projected tables to OGC:CRS84 (longitude, latitude) with PROJ on import.

## Write a schema

Start a folder with one `schema.toml`. Put `name`, `version` and `crs` at the top. Give every kind and property an `about`. Use small letters and underscores for properties.

```toml
name = "park"
version = 1
crs = "OGC:CRS84"

[kind.ParkSlide]
is = "none"
about = "A slide with a survey."

[kind.ParkSlide.geometry]
holds = "line_z"
required = true
unit = "mm"
datum = "park-bench-1"
severity = "error"
about = "Downhill, with heights above the park datum."
```

In the sketch `is = "none"` leaves geometry to properties. Use this on every new kind. Prefer `geometry` for a single shape. A single geometry under **any** name is automatically primary. With two, give each its own property, say `outline` and `handle`. Write `primary = true` inside exactly one of their property tables and omit it on the other. On a kind with no positions just omit both properties. The old `is = "line"` and special `at` belong together on old maps.

## Write the rows

One JSON object holds `crs` and a list per kind. Repeat `"crs":"OGC:CRS84"` on every map and edit. An absent or different system refuses the whole map. Use singular snake case, so `ParkSlide` becomes `park_slide`. An `id` is a unique text of 1 to 64 printable ASCII characters without spaces, and can be the only field on a notice without properties. Put properties beside it. Each vertex starts with **longitude, latitude in whole nanodegrees**. A step of 10000 near the park origin covers about 1.1 m. Add height last. Zero is measured zero.

```json
{"crs":"OGC:CRS84","park_slide":[{"id":"C","geometry":[[0,0,800],[0,12000,300],[0,29000,0]]}]}
```

When migrating, the old point `"at":[[8000,12000]]` becomes `"geometry":[12000,8000]`. Flip the two axes exactly once. Keep the old order when reading old files.

Write `required = true` on each geometry in this sketch. That requires its plan. The type determines the promise about heights. Give `unit` and `datum` on every Z property. Omit both on a plan. Choose a stable name for the shared reference. `park-bench-1` is this park’s example, the level of the brass mark at the gate. Use whole counts of `um`, `mm` or `m`. Say what zero means in `about`.

| Write in `holds` | Write in the row | What the rule can count on |
| --- | --- | --- |
| `point`, `line` | One pair, or a list of at least two pairs | Plan only. Reading height fails at build. |
| `point_z`, `line_z` | Triples | A whole height at **every** vertex |
| `line_maybe_z` | Triples, with `null` allowed at any or all vertices | The rule decides what to do if the height is absent. |
| `multi_line` | `[[[0,0],[0,10000]],[[0,50000],[0,70000]]]` | One or more lines, each with at least two vertices. Length adds them without the gap. |
| `polygon` | The object below | Area excludes the holes. All rims belong. |

```json
{"shell":[[0,0],[0,80000],[80000,80000],[80000,0]],"holes":[[[10000,10000],[10000,20000],[20000,10000]]]}
```

Always give a list of rings for `holes`, even `[]`. Draw three or more corners per ring, either way round. Leave off the repeated closing corner. Keep holes strictly inside the shell. Rings cannot cross or touch. The default finding points at the first stored vertex of the primary shape, on the shell or first part. This display choice gives a multipart walk no single start or direction of travel.

An empty survey on `line_maybe_z` looks like `[[0,0,null],[0,10000,null]]`. On `line_z` those same values break the promise. Supply pairs on a plain `line`.

For mixed surveys use two kinds if one **must** have heights and the other never needs them. Use one `line_maybe_z` if the survey is simply incomplete. A required whole number uses `holds = "whole number"` and `required = true`. Severity defaults to error. Use `error`, `warning` or `info`.

## Read a report

In a rule's settings, `needs = ["geometry.z"]` requires a complete survey. Replace `geometry` with the property’s name, for instance `needs = ["handle.z", "sill_um"]` when measuring a handle above a required sill. `needs = []` lets a plan rule run without one. Leaving out `needs` requires all promises on the row. In Python ask for `slide.geometry.start().height_um()`. For a required survey the answer is a number, for an optional survey it can be `None`.

A missing required height makes a `schema.height` finding. Compare `measured` good vertices to `limit.value` required ones. `at` identifies the first bad vertex. For `schema.required`, zero of one means the field was missing or invalid. Read `detail` to tell which. Vertex numbers start at zero. Source rows start at one. Find a gap’s `cause` by matching the entire finding `key`. Read original ids in `subjects`. A profile can change `severity`. Check `original_severity` and `why` to see what changed. Even a reasoned exception leaves the gap in force. A gap is never a pass. The sketch takes whole JSON maps and skips spatial searches.
