# Named park rails on layout 2

## Cost of opening and reading 100,000 lines

Medians in milliseconds on a shared Xeon Platinum 8573C, using the repository's
release toolchain. The run compares main at `5e103c5` to layout 2 at
`9fee251`, including the review changes through `8b1e3c2`. Lower is faster.

| Park rail | Operation | main | layout 2 | change |
| --- | --- | ---: | ---: | ---: |
| `line` | Load | 99.836 | 64.924 | −35.0% |
| `line` | Read lengths | 11.397 | 7.207 | −36.8% |
| `line_z` | Load | 115.721 | 74.474 | −35.6% |
| `line_z` | Read lengths and first heights | 16.583 | 13.357 | −19.5% |

From the checkout, use a disposable worktree alongside this one.

```sh
git worktree add --detach ../rails-main 5e103c5
python bench/lines/run.py ../rails-main
```

[The runner](run.py) builds [one probe](../../engine/examples/geometry_cost.rs)
in both trees. Only the fixture and the calls into main use main's spelling.
The same 100,000 park rails run east for 10,000 nanodegrees at successive
latitudes, with two vertices each. Surveyed rails start at 800 mm and end at
−1 mm. Each observation opens a fresh map. Load times `rows::edit` on JSON
already in memory, including validation, projection and computing each plan
length. Reading makes 20 complete passes, two million property lookups and
length reads. Surveyed passes also read two million first heights in µm.
The runner checks the row counts and the sums across both builds.

Four pairs of runs alternate which build goes first. Each run drops two
warmups and keeps ten observations. These are 40-sample medians for direct
engine access on simple valid rows. They exclude fixture generation, layout
parsing, rule calls, spatial searches, edits to existing rows and reporting.
The ten percent budget applies independently to loading and reading. Expect
variation on shared machines.

The common line table streams into flat columns. A slot holds its property
number, length and survey offset. Heights occupy one array with a missing
bitmap allocated as needed. The indexed length moves work into loading.
The reader keeps diagnostics off the path for sound rows.

## Judging open park maps in Node

A separate test times `report(core, [rule])` on a map already open in Node
24.22.3. Each cell is the median percentage change in elapsed time within
paired passes. A negative value means faster. The base is `5e103c5` and the
reviewed version is `ab1574e`.

| 100,000 rows | Reviewed vs main | Guard in WebAssembly vs reviewed | Guard in WebAssembly vs main |
| --- | ---: | ---: | ---: |
| Plain, `swing.room` | +18.3% | −15.4% | +1.9% |
| Surveyed, `chute.grade` | +95.1% | −33.1% | +34.0% |

Use the Rust rules from the playground and the park, respectively. Row i runs
east from longitude i to i + 30,000 nanodegrees on the equator. Give each
swing two seats and age group `all`. Give each dry chute heights of 750 and
0 mm. All rows pass. Check each report against the first after timing it.
Each of two runs used six warmups and 36 timed passes, cycling through all
six orders of the three builds. The first run pinned Node to one CPU. The
second used the default affinity. Other builds shared the machine, so the
small difference for swings falls within the variation between runs.

In a separate V8 profile of `Rule.all()`, crossing into JavaScript and
checking each read there took 9% of plain samples and 24% of surveyed
samples. Checking in the WebAssembly export removes those crossings.
The swing makes three calls per row. The chute makes eight, including
two calls to `geometry_of` to open the survey and two to `geometry_height`
to read it.
Those two operations accounted for about 11% and 7% of the revised chute
profile, respectively, including their callees. The owner, type, lifetime
and height checks still apply on every read.

## What changed in the park

* The file and module boundary is layout 2, rule and measurement format 3,
  core revision 2. Removed the format 1 reader, kind shape declarations,
  latitude-first rows, special `at` and parallel `heights_mm` columns,
  untyped height reads, `was` aliases, prior word sets and the page fallback. Rebuild the
  modules together. There is no converter. A finding's `at` still marks its
  location. It has no special meaning in a map row.
* Each map and edit names `OGC:CRS84`. Positions and piece boundaries give
  longitude first. The park's places stay put because both coordinates
  traded slots. The [author page](../../docs/geometry.md) defines integer
  units, datum, null samples and separate plan and height severities.
* Actionable checks use `rule`, `subjects` and `detail`, with no duplicate
  `code`, `id` or `text` fields. Only refusal goes in `problems`. A broken
  plan leaves a rejected row as evidence. An unsound survey on a usable
  plan keeps that plan live. Gaps name the check's key in `cause`. Profile
  changes affect severity without making a blocked read safe.
* In [the results map](../../tests/park/results.json) `upright` has two
  identical horizontal positions. It now has a `schema.geometry` finding
  and one linked `chute.grade` gap. Previously the grade divided by zero.
  `wet` still declines a measurement. `steep` still fails. The room rule
  still emits two findings, three with the room profile.
* The [key test](../../tests/test_results.py) has 129 findings and one gap.
  The extra finding beyond 128 rule results names `lost`'s missing link
  target. The gap records the withheld judgement. The reviewed judge also
  distinguishes an absent population from a known empty one. The small
  park maps now give `"net":[]` where there are no nets. `post.load`
  and `post.passage` each check six examples again, including no frames.
  `post.clear` can stop at the first certain neighbour. It checks that
  frame's own posts. A more distant rejected frame can still block
  `post.room` when the rule continues the search.
* In [the writing trial](../../tests/survey), the author chose `descent`
  and a 1,250 mm limit. Oak drops 1,350 mm and meadow drops 1,230 mm.
  `make test-geometry` checks both maps, each language and the profile.
  The second rule reads a height only on slides longer than 10 m.

## Choices left open

One kind has at most one drawing, including inheritance. To support several,
choose a primary for pins and search, then give each property its own slot in
[the plan store](../../engine/src/map/lines.rs). A polygon has one implicitly
closed shell and the park's even-odd fill. Before adding holes or parts,
decide the ring and crossing rules. Add part and ring ranges only to the
shapes that use them, then add typed operations in
[the view boundary](../../engine/src/session/views.rs) and the generators.
There is no search over named properties. Flat systems need a frame,
origin, units and distance semantics in the layout digest before the reader
can accept them. Vertical datum conversion is also outside this release.
