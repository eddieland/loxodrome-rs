# The nearest boardwalk

At each water gauge, check the nearest boardwalk within five metres.
Its entrance must be at least 300 mm above the park datum. No walk
in range means skip. Work in the parent of `bank/` for these imports.

`bank/schema.toml`

```toml
name = "bank"
version = 1
crs = "OGC:CRS84"

[kind.Gauge]
about = "Water gauge."
[kind.Gauge.geometry]
holds = "point"
required = true
about = "Gauge foot."

[kind.Walk]
about = "Boardwalk."
[kind.Walk.deck]
holds = "line_maybe_z"
required = true
unit = "mm"
datum = "park"
about = "From the entrance, with heights above the park datum."
```

`bank/rules/gauge_deck.py`

```python
from loxodrome.rules import (
    AtLeast,
    Done,
    Example,
    Length,
    Result,
    check,
    draw,
    emit,
    fails,
    limit,
    m,
    meters,
    mm,
    near,
    no_verdict,
    rule,
    setting,
)

from bank.kinds import Gauge, Walk


@rule("gauge.deck", version=1, severity="warning", reach=meters(5))
def gauge_deck(
    gauge: Gauge,
    min_height_mm: AtLeast[Length] = limit(mm(300), round_to=mm(1), why="Keep the entrance above high water."),
    radius_m: Length = setting(m(5), why="The gauge covers this stretch of bank."),
) -> Result:
    """Is the nearest boardwalk high enough at its entrance?"""
    for walk in near(Walk, gauge, radius_m):
        deck = walk.deck
        start = deck.start()
        emit(walk, lambda: check(deck.height_at(start) >= min_height_mm, at=start))
        break
    return Done()


G = draw(Gauge, "G", [(0, 0)])
A = draw(Walk, "A", deck=[[1, 0, 299], [2, 0, None]])
Z = draw(Walk, "Z", deck=[[1, 0, 300], [2, 0, None]])
U = draw(Walk, "U", deck=[[0, 0, None], [1, 0, 400]])
EXAMPLES = [
    Example("Tie", [G, Z, A], fails("G@A", mm(299), at=(1, 0))),
    Example("At the limit", [G, Z]),
    Example("Missing entrance", [G, U, Z], no_verdict("G@U", "missing_height")),
    Example("No candidate", [G]),
]
```

`bank/map.json`

```json
{"crs":"OGC:CRS84","gauge":[{"id":"G","geometry":[0,0]}],"walk":[
  {"id":"Z","deck":[[9000,0,299],[18000,0,null]]},
  {"id":"A","deck":[[9000,0,300],[18000,0,null]]}
]}
```

```sh
lox try bank/rules/gauge_deck.py --map bank/map.json
```

The search measures to the whole drawing. It visits the nearest first,
then breaks ties by id. Identical plan positions preserve a tie when
examples turn. On the map A now has 300 mm. Record passes to verify
`gauge.deck/G@A` even with the rows reversed.

`reach` must cover the largest allowed `radius_m`. Test the search
just inside and outside its edge. A point converted to the map grid
can move a fraction of a millimetre before the search. Examples run
at four places on Earth. Even with `north_up=True` the grid changes.
Try 4.999 and 5.001 m in the examples. Check a nominal 5 m separately
on the original map and explain the key. Keep any difference for review.

The callback keeps a missing height on the chosen pair. At the first
vertex only that height matters. Between vertices both ends matter.
`break` keeps just the first partner. Remove it to check each walk.
`Done()` ends a rule that sends its answers, also when it sent none.

For plan distance use `gauge.distance_to(walk)` on the two rows.
For signed rise use `deck.height_at(deck.end()) - deck.height_at(start)`.
A missing end gives a gap even when every interior height is known.
Search, emissions, survey heights and extra settings are experimental.
