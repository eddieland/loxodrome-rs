**Let a rule in one language carry its settings. Keep the file when people
share it.** Offer a final TOML block and support existing files for at least
one release. A second implementation is the strongest case against moving.
In park, deleting one small file would often turn one limit into three copies.

## One decision per number

[At 9811564](settings-inside/count.py), 61 files have severity and a primary
setting (58 integers, three shared names). There are 58 reasons, 14 ranges,
nine trials, nine exception lists and five `[numbers]` tables. **46** contain
only scalars. **51** have no nested table, **56** no table heading.

Append this to [post.passage](../tests/park/rules/post_passage.py) in a
Python-only park, removing its TOML file.

```python
# /// lox
# severity = "warning"
# trial = true
# min_gap_mm = 1000
# why = "Leave room between the two slides that hang from a shared support."
# ///
```

Putting `AtMost("max_apples", 3, why="Protect young branches.")` in
`@rule` saves a repeated name. On chute.run it needs inputs, ranges, an alternative
selector and a second limit. A module constant can handle those, but a
computed value can depend on imports. Both need translations, comment
handling and source locations in three languages. The final block costs
two markers and a scroll. It keeps every code line stable and a number edit
recognisable without importing the rule. [TypeScript](../tests/park/rules/post_fills.ts)
and [Rust](../tests/park/rules/post_keeps.rs) use a folding region.

Keep `Length` and `max_tether_mm`. A typed `mm(1500)` catches some mistakes
in code but repeats the scale. The suffix fixes the whole unit for
ranges, profiles and findings. Even with `exact=True` the engine needs the
unit to compare an unrounded reading.

## Five moves in full

Expand a pair. Read plain and minus lines for the original files, plain
and plus lines for the single file. Each includes all examples.

<details>
<summary>The plain count · frame.posts</summary>

```diff
--- a/frame_posts.toml
+++ /dev/null
@@ -1,3 +0,0 @@
-severity = "warning"
-max_posts = 2
-why = "The installation sheet has room for two entries."
--- a/frame_posts.py
+++ b/frame_posts.py
@@ -1,19 +1,25 @@
 from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

 from tests.park.kinds import Frame, Post, Slide


 @rule("frame.posts", version=1, limit=AtMost("max_posts"))
 def frame_posts(frame: Frame) -> Measured:
     """Count every post entry on the installation sheet."""
     return Measured(frame.written(Frame.posts))


 POST = draw(Post, "P", [(0, 0)])
 EXAMPLES = [
     Example("Two entries, one post on the map", [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P", "Q"])]),
     Example(
         "Repeats count", [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P", "Q", "P"])], fails("S", 3, at=(0, 0))
     ),
     Example("No list", [draw(Slide, "S", [(0, 0), (1, 0)])], no_verdict("S", "missing_link")),
 ]
+
+# /// lox
+# severity = "warning"
+# max_posts = 2
+# why = "The installation sheet has room for two entries."
+# ///
```

</details>

<details>
<summary>A range and an exact limit · post.tether</summary>

```diff
--- a/post_tether.toml
+++ /dev/null
@@ -1,4 +0,0 @@
-severity = "error"
-max_tether_mm = 1500
-range = [1000, 2000]
-why = "The tether must reach the post"
--- a/post_tether.py
+++ b/post_tether.py
@@ -1,22 +1,29 @@
 from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, no_verdict, rule

 from tests.park.kinds import Frame, Post, Slide


 @rule("post.tether", version=1, each=Frame.posts, limit=AtMost("max_tether_mm", Length, exact=True))
 def post_tether(frame: Frame, post: Post) -> Measured:
     """How long is the tether from the start of a frame to each post?"""
     return Measured(frame.start().distance_to(post.place())).at(post.place())


 _slide = draw(Slide, "S", [(0, 0), (0, 2)], posts=["P"])

 EXAMPLES = [
     Example("Just short", [_slide, draw(Post, "P", [(1.4997, 0)])]),
     Example(
         "Just long",
         [_slide, draw(Post, "P", [(1.5003, 0)])],
         fails("S/P", mm(1500.3), at=(1.5003, 0)).within(mm(0.2)),
     ),
     Example("Missing post", [_slide], no_verdict("S/P", "schema")),
 ]
+
+# /// lox
+# severity = "error"
+# max_tether_mm = 1500
+# range = [1000, 2000]
+# why = "The tether must reach the post"
+# ///
```

</details>

<details>
<summary>Four overlapping exceptions · net.tested</summary>

```diff
--- a/net_tested.toml
+++ /dev/null
@@ -1,10 +0,0 @@
-severity = "error"
-min_weight_kg = 200
-range = [10, 500]
-why = "Three children and their bags"
-except = [
-  { where = { age_group = "toddlers" }, min_weight_kg = 50 },
-  { where = { corner = "old" }, off = true },
-  { where = { corner = "new" }, min_weight_kg = 80, off = false },
-  { where = { corner = "new", age_group = "toddlers" }, min_weight_kg = 20 },
-]
--- a/net_tested.py
+++ b/net_tested.py
@@ -1,40 +1,53 @@
 from typing import Any

 from loxodrome.rules import AtLeast, Drawn, Example, Measured, draw, fails, no_verdict, rule

 from tests.park.kinds import Corner, Net, Weight


 @rule(
     "net.tested",
     version=1,
     limit=AtLeast("min_weight_kg", Weight),
 )
 def net_tested(net: Net) -> Measured:
     """A net was tested with enough."""
     return Measured(net.tested_with)


 CORNERS = [draw(Corner, "old", part_of=None), draw(Corner, "new", part_of="old")]


 def _net(**values: Any) -> Drawn:
     return draw(Net, "N", [(0, 0), (4, 0)], **{"corner": None, "age_group": "all", **values})


 EXAMPLES = [
     Example("Enough", [_net(tested_with=Weight(199_500, "g"))]),
     Example("Not enough", [_net(tested_with=Weight(199, "kg"))], fails("N", Weight(199, "kg"), at=(0, 0))),
     Example("Toddlers weigh less", [_net(tested_with=Weight(50, "kg"), age_group="toddlers")]),
     Example("Nobody looks in the old corner", [*CORNERS, _net(tested_with=Weight(1, "kg"), corner="old")]),
     Example("But in the new one in it", [*CORNERS, _net(tested_with=Weight(80, "kg"), corner="new")]),
     Example(
         "Where both hold, theirs holds",
         [*CORNERS, _net(tested_with=Weight(19, "kg"), corner="new", age_group="toddlers")],
         fails("N", Weight(19, "kg"), at=(0, 0)),
     ),
     Example(
         "The corner is not on the map", [_net(tested_with=Weight(80, "kg"), corner="new")], no_verdict("N", "schema")
     ),
     Example("Nobody tested it", [_net()], no_verdict("N", "missing_value")),
 ]
+
+# /// lox
+# severity = "error"
+# min_weight_kg = 200
+# range = [10, 500]
+# why = "Three children and their bags"
+# except = [
+#   { where = { age_group = "toddlers" }, min_weight_kg = 50 },
+#   { where = { corner = "old" }, off = true },
+#   { where = { corner = "new" }, min_weight_kg = 80, off = false },
+#   { where = { corner = "new", age_group = "toddlers" }, min_weight_kg = 20 },
+# ]
+# ///
```

</details>

<details>
<summary>A second number shared through the schema · chute.band</summary>

```diff
--- a/chute_band.toml
+++ /dev/null
@@ -1,8 +0,0 @@
-severity = "error"
-level_mm = 1000
-range = [500, 2500]
-why = "Up to a metre counts as one level"
-except = [{ where = { staffed = true }, level_mm = 1200, room_mm = 2800 }]
-
-[numbers]
-room_mm = "headroom_mm"
--- a/chute_band.py
+++ b/chute_band.py
@@ -1,33 +1,44 @@
 from loxodrome.rules import Band, Drawn, Example, Length, Measured, draw, emit, fails, mm, near, no_verdict, rule

 from tests.park.kinds import Chute, crossings


 @rule("chute.band", version=1, limit=Band("level_mm", "room_mm", Length), reach=mm(10))
 def chute_band(chute: Chute) -> Measured:
     """At the first crossing, leave room under the higher chute or keep both at one level."""
     for other in near(Chute, chute, mm(10)):
         for at in crossings(chute, other):
             gap = chute.geometry.height_at(at) - other.geometry.height_at(other.nearest(at))
             if gap > mm(0):
                 emit(other, Measured(gap).at(at))
             break
     return Measured.nothing()


 def _pair(height: int, **flags: bool) -> list[Drawn]:
     return [
         draw(Chute, "A", geometry=[(-1, 0, mm(height)), (1, 0, mm(height))], **flags),
         draw(Chute, "B", geometry=[(0, -1, mm(0)), (0, 1, mm(0))]),
     ]


 EXAMPLES = [
     Example("One level", _pair(1000, staffed=False)),
     Example("Above", _pair(1001, staffed=False), fails("A@B", mm(1001), at=(0, 0))),
     Example("Below", _pair(2999, staffed=False), fails("A@B", mm(2999), at=(0, 0))),
     Example("Room", _pair(3000, staffed=False)),
     Example("With staff", _pair(2800, staffed=True)),
     Example("Unknown", _pair(1100), no_verdict("A@B", "missing_value")),
     Example("Either way", _pair(2000), fails("A@B", mm(2000), at=(0, 0))),
 ]
+
+# /// lox
+# severity = "error"
+# level_mm = 1000
+# range = [500, 2500]
+# why = "Up to a metre counts as one level"
+# except = [{ where = { staffed = true }, level_mm = 1200, room_mm = 2800 }]
+#
+# [numbers]
+# room_mm = "headroom_mm"
+# ///
```

</details>

<details>
<summary>The hardest case, two limits, an input and either flag · chute.run</summary>

```diff
--- a/chute_run.toml
+++ /dev/null
@@ -1,9 +0,0 @@
-severity = "error"
-max_start_mm = 2000
-range = [1500, 2500]
-why = "Height of the platform"
-except = [{ any = [{ staffed = true }, { has_rail = true }], max_end_mm = 450 }]
-
-[numbers]
-min_run_mm = { value = 1000, range = [500, 1500], why = "Exclude short steps" }
-max_end_mm = { value = 300, range = [100, 500], why = "One step down" }
--- a/chute_run.py
+++ b/chute_run.py
@@ -1,53 +1,65 @@
 from loxodrome.rules import (
     AtMost,
     Drawn,
     Example,
     Input,
     Length,
     Measured,
     also,
     draw,
     fails,
     mm,
     no_verdict,
     rule,
     setting,
 )

 from tests.park.kinds import Chute


 @rule(
     "chute.run",
     version=1,
     limit=AtMost("max_start_mm", Length),
     numbers=[Input("min_run_mm", Length), AtMost("max_end_mm", Length)],
 )
 def chute_run(chute: Chute) -> Measured:
     """Both ends of a ride must be low enough."""
     if chute.geometry.length().rounded("mm") < setting("min_run_mm", Length):
         return Measured.nothing()
     also("max_end_mm", chute.geometry.height_at(chute.end()))
     return Measured(chute.geometry.height_at(chute.start()))


 def _ride(start: int, end: int, **flags: bool) -> Drawn:
     return draw(Chute, "C", geometry=[(0, 0, mm(start)), (2, 0, mm(end))], **flags)


 def _alone(start: int, end: int) -> Drawn:
     return _ride(start, end, staffed=False, has_rail=False)


 EXAMPLES = [
     Example("At both limits", [_alone(2000, 300)]),
     Example("High platform", [_alone(2001, 300)], fails("C", mm(2001), at=(0, 0)).breaking("max_start_mm")),
     Example("High exit", [_alone(1900, 301)], fails("C", mm(301), at=(0, 0)).breaking("max_end_mm")),
     Example("Both high", [_alone(2001, 301)], fails("C", mm(2001), at=(0, 0)).breaking("max_start_mm")),
     Example("Staff", [_ride(1800, 450, staffed=True)]),
     Example("Rail", [_ride(1800, 450, has_rail=True)]),
     Example("Either might help", [_ride(1800, 301)], no_verdict("C", "missing_value")),
     Example("Too high either way", [_ride(1800, 451)], fails("C", mm(451), at=(0, 0)).breaking("max_end_mm")),
     Example("Short step", [draw(Chute, "C", [(0, 0), (0.999, 0)])]),
     Example("Just long enough", [draw(Chute, "C", [(0, 0), (1, 0)])], no_verdict("C", "missing_height")),
 ]
+
+# /// lox
+# severity = "error"
+# max_start_mm = 2000
+# range = [1500, 2500]
+# why = "Height of the platform"
+# except = [{ any = [{ staffed = true }, { has_rail = true }], max_end_mm = 450 }]
+#
+# [numbers]
+# min_run_mm = { value = 1000, range = [500, 1500], why = "Exclude short steps" }
+# max_end_mm = { value = 300, range = [100, 500], why = "One step down" }
+# ///
```

</details>

## What the file buys

| Who cares | What survives the move |
| --- | --- |
| Author and porter | [Python](../loxodrome/src/loxodrome/rules/load.py) and [fill or finish](../schema/src/module.rs) hand text to [one engine reader](../engine/src/settings.rs) at build time. The block preserves that. A shared file also prevents ports drifting. |
| Example writer | One filled declaration supplies every drawing and the default map. Profiles leave those drawings alone. Across rules, [shared](../tests/park/schema.toml) supplies passage_mm to post.room and post.clear. |
| Operator | [Native](../host/src/judging.rs) reads a replacement beside **Wasm** whenever present, regardless of age. [The page](../page/rules.mjs) takes text. An [older override](../tests/test_settings_inside.py) raised the tether limit from 1500 to 1501 mm and cleared one finding without a build. Profiles work within ranges. Shipping a revised default needs a build. |
| Reviewer who reads no code | A file gives a clean policy diff, separate permissions and TOML tooling. A block can be read alone. A profile gives separate review only for local choices. Keep the file where that boundary matters. |
| Profile owner | Moving settings or changing a reason leaves the rule version alone. A profile pins the version for numbers. [Bump it](numbers.md#change-a-number) when author changes alter answers. Neither spelling enforces that discipline. |

## What changed in park

`lox upgrade FOLDER --settings` previews both edits without importing.
Add `--write` to move comments too. A block plus a file fails with both
locations. Five unshared files moved here (two Python, two TS, one Rust).
32 stayed shared. The foreign fixtures deliberately test host failures.
[Tests](../tests/test_settings_inside.py) locate a bad name or severity at
the setting and a bad unit suffix at the Python declaration.

In a [Python-only copy](settings-inside/compare.mjs) all 32 migrated, including
30 with siblings in the checkout. Layout and all modules matched the tag
byte for byte. Source digests changed. Native and Chromium matched before
and after on 154 examples and nine maps under defaults and both profiles.
The 27 reports totalled 385 passes, 334 findings and 580 gaps including trials.

[Warm watch](settings-inside/watch.py) times are medians in ms over 30
saves alternating post.clear between 1050 and 1200 mm. One post changes
verdict. Neither form recompiled or measured the map again. The last
column includes polling and settling.

| Location | Read and fill | Examples, apply and judge | Save to JSON |
| --- | ---: | ---: | ---: |
| Tag, file | 0.84 | 10.43 | 92.53 |
| Prototype, file | 0.93 | 10.65 | 92.73 |
| Prototype, block | 0.90 | 10.11 | 89.99 |

One machine and a small map cannot establish a speed advantage. An input
change discards readings. Code changes and saved comparison tables can
force a rebuild. The upgrader skips Python ids it cannot read literally.
Reviewer preference and parity across languages remain untested.
[Repeat the checks](settings-inside/README.md).
