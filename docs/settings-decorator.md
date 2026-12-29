# Put each default beside its limit

`AtMost("max_posts", value=2, why="Two entries fit.")` keeps the name for
profiles and findings. `Length` still selects the quantity, the suffix selects
its unit, and `exact=True` still controls comparison. Put severity and
`trial=True` on the rule. The loader turns literals or local uppercase literal
constants into the same TOML the engine judges. Imported calculations are
refused so a warm edit needs no Python execution.

[Same 32 Python rules](settings-decorator/README.md), 154 examples, byte-identical
ordinary modules against v0.1.0 with the same measurements. Native and Chromium
agreed before and after on nine maps with defaults and both profiles. All 27
reports matched, including 385 passes, 334 findings, 580 gaps and no stops.

| Question | [TOML block](https://github.com/eddieland/loxodrome-rs/blob/a80e9a27f0f9fd5a9d43be0c4e67a82269cfe0a9/docs/settings-inside.md) | Typed decorator |
| --- | --- | --- |
| Physical lines, declarations alone | 1,501 total, 258 declarations | 1,489 total, 231 declarations |
| Repeated limit names in declarations | 42 | 7, all overrides |
| Warm literal edit, median ms over 30 saves | 0 builds, 0.82 prepare, 9.56 judge, 92.61 to reply | 0 builds, 3.70 prepare, 8.86 judge, 94.69 to reply |
| Exceptions | Ordered `where` or `any` tables | Ordered `When` with `where` or `any_of`, typed `limits`, `off` and severity |
| Shared numbers | `min_room_mm = "passage_mm"` | `value=Shared("passage_mm")` |
| Languages | One syntax in all three | Python plus one compiled [TypeScript](settings-decorator/frame_posts.ts) and [Rust](settings-decorator/frame_posts.rs) rule each |
| Maintenance | 381 added source lines, one block reader | 703 added, typed APIs, Python expression reader, source mapping and migration |
| Five [typos](settings-decorator/typos.py) | Pyright and mypy caught 0 | Each caught 3 at the argument |
| `"warnng"` | `lox check` lists severities | Pyright and mypy list allowed literals |
| `"1000"` | Check suggests a number or shared name | Both expect integer or Shared |
| `(1, "4")` or equivalent array | Check explains bounds | Both expect two integers, Pyright identifies the second |
| `max_tether_mx` | Check lists units | Same |
| Override `max_edn_mm` | Check lists names | Same |

Pyright 1.1.414 supplied editor diagnostics and mypy 2.5 ran separately.
`lox check` located all five in both forms. A module constant can also feed
the measurement, so changing it rebuilt the rule in 127 ms including preparation,
then judging took 9 ms, 219 ms to reply. The file took 93 ms to reply.

## Five complete migrations

<details><summary>A count · frame.posts</summary>

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.park.kinds import Frame, Post, Slide


# lox: original def at 7
@rule(
    "frame.posts",
    version=1,
    severity="warning",
    limit=AtMost("max_posts", value=2, why="The installation sheet has room for two entries."),
)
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
```

</details>

<details><summary>Range and exact comparison · post.tether</summary>

```python
from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, no_verdict, rule

from tests.park.kinds import Frame, Post, Slide


# lox: original def at 7
@rule(
    "post.tether",
    version=1,
    each=Frame.posts,
    severity="error",
    limit=AtMost(
        "max_tether_mm", Length, exact=True, value=1500, range=(1000, 2000), why="The tether must reach the post"
    ),
)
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
```

</details>

<details><summary>Four exceptions · net.tested</summary>

```python
from typing import Any

from loxodrome.rules import AtLeast, Drawn, Example, Measured, When, draw, fails, no_verdict, rule

from tests.park.kinds import Corner, Net, Weight


# lox: original def at 13
@rule(
    "net.tested",
    version=1,
    severity="error",
    limit=AtLeast("min_weight_kg", Weight, value=200, range=(10, 500), why="Three children and their bags"),
    exceptions=[
        When(where={"age_group": "toddlers"}, limits={"min_weight_kg": 50}),
        When(where={"corner": "old"}, off=True),
        When(where={"corner": "new"}, off=False, limits={"min_weight_kg": 80}),
        When(where={"corner": "new", "age_group": "toddlers"}, limits={"min_weight_kg": 20}),
    ],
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
```

</details>

<details><summary>A shared upper end · chute.band</summary>

```python
from loxodrome.rules import (
    Band,
    Drawn,
    Example,
    Length,
    Measured,
    Shared,
    When,
    draw,
    emit,
    fails,
    mm,
    near,
    no_verdict,
    rule,
)

from tests.park.kinds import Chute, crossings


# lox: original def at 7
@rule(
    "chute.band",
    version=1,
    severity="error",
    limit=Band(
        "level_mm",
        "room_mm",
        Length,
        value=1000,
        range=(500, 2500),
        why="Up to a metre counts as one level",
        upper_value=Shared("headroom_mm"),
    ),
    reach=mm(10),
    exceptions=[When(where={"staffed": True}, limits={"level_mm": 1200, "room_mm": 2800})],
)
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
```

</details>

<details><summary>An input, a second limit and alternative selectors · chute.run</summary>

```python
from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Input,
    Length,
    Measured,
    When,
    also,
    draw,
    fails,
    mm,
    no_verdict,
    rule,
    setting,
)

from tests.park.kinds import Chute


# lox: original def at 26
@rule(
    "chute.run",
    version=1,
    severity="error",
    limit=AtMost("max_start_mm", Length, value=2000, range=(1500, 2500), why="Height of the platform"),
    numbers=[
        Input("min_run_mm", Length, value=1000, range=(500, 1500), why="Exclude short steps"),
        AtMost("max_end_mm", Length, value=300, range=(100, 500), why="One step down"),
    ],
    exceptions=[When(any_of=[{"staffed": True}, {"has_rail": True}], limits={"max_end_mm": 450})],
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
```

</details>

`lox upgrade FOLDER --settings` previews the diff. Add `--write` to move
unshared Python files. Comments move above the rule. Unsupported forms stay
on disk. A file plus a decorator reports both paths. The mixed park moves two
rules and keeps 30 shared files.

**I would choose the decorator for new Python rules and keep the file for shared
rules and independent review.** I changed my mind because the editor caught
three mistakes and 35 repeated names disappeared. The strongest cost is
preserving module identity. In 29 migrations the compiler needed the old
function line for fault codes and literal records. Debug builds use current
lines. Rust needed a separate guest build to preserve its stamp. Keep existing
files supported and defer a three-language rollout until those costs are settled.
