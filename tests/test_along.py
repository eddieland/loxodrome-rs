"""Profiles in plain Python. tests/along.mjs compares the bits with the page."""

import json
import math
import struct
from pathlib import Path

import pytest
from loxodrome.rules import NoVerdict, core, height_above, heights, meters, mm, nearest_gap, paired_gap, position
from loxodrome.rules.errors import told
from loxodrome.rules.load import Use
from loxodrome.rules.run import Live, Map

from tests.park.kinds import Chute, Weight

PARK = Use(Path("tests/park"))
ROWS = {
    "crs": "OGC:CRS84",
    "chute": [
        {"id": "A", "geometry": [[0, 0, 0], [10000, 0, 3000], [40000, 0, 0]]},
        {"id": "B", "geometry": [[40000, 20000, 0], [15000, 10000, 900], [0, 16000, 1000]]},
        {"id": "C", "geometry": [[40000, 0, None], [70000, 0, None]]},
    ],
}


def _lines() -> list[Chute]:
    return [Chute(n) for n in core.things(PARK.schema.kinds.index(Chute))]


def test_height_is_weighted_by_length_and_only_unknown_where_needed() -> None:
    on = Map.of_rows(PARK.schema, ROWS)
    try:
        a, _, c = _lines()
        p = heights(a)
        assert p.min().after == mm(0)
        assert p.max().value == meters(3)
        assert p.mean().count("m") == pytest.approx(1.5)
        assert p.share_below(meters(1)) == pytest.approx(1 / 3)
        assert p.max_rate() == pytest.approx(3 / p.max().after.count("m"))
        assert p.rate_at(p.max().after) < 0
        assert p.trim(mm(50)).at(mm(20)).after == mm(70)
        assert heights([a, c]).first(mm(500)).mean() > mm(0)
        with pytest.raises(NoVerdict):
            heights([a, c]).mean()
        with pytest.raises(NoVerdict):
            height_above(a, c).min()
        assert paired_gap(a, c).max().value > mm(0)
        with pytest.raises(TypeError, match="length"):
            p.share_below(Weight(10, "g"))  # type: ignore[arg-type]
        with pytest.raises(NoVerdict):
            p.between(meters(1), meters(1))
        with pytest.raises(NoVerdict):
            p.first(meters(10))
        with pytest.raises(NoVerdict):
            paired_gap(a, [])
    finally:
        on.close()


def test_five_meters_on_the_drawing_can_be_too_short_for_a_window() -> None:
    run = [[*position(2, 51, meters(x), mm(0)), z] for x, z in [(0, 800), (5, 0)]]
    on = Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", "chute": [{"id": "C", "geometry": run}]})
    try:
        [chute] = _lines()
        line = heights(chute)
        assert round(line.length().count("mm"), 2) == 4999.97
        with pytest.raises(NoVerdict):
            line.at(meters(5))
        with pytest.raises(NoVerdict):
            line.change_over(meters(5))
        window = min(meters(5), line.length())
        assert line.at(window).value == mm(0)
        assert line.change_over(window).min().value.count("mm") == pytest.approx(-800, abs=1e-9)
        with pytest.raises(OverflowError) as overflow:
            line.change_over(meters(1e308))
        assert "change_over(m(5))" in told(overflow.value)
        with pytest.raises(OverflowError) as overflow:
            line.change_over(mm(1) + meters(1e308))
        assert "change_over(m(5))" in told(overflow.value)
        with pytest.raises(OverflowError) as overflow:
            line.change_over(
                mm(1)  # The second term starts on another line.
                + meters(1e308)
            )
        assert "change_over(m(5))" in told(overflow.value)
        with pytest.raises(OverflowError) as outside:
            meters(1e308) + line.change_over(mm(1)).min().value
        assert "change_over" not in told(outside.value)
        with pytest.raises(ValueError, match="positive"):
            line.change_over(mm(0))
        with pytest.raises(ValueError, match="heights"):
            paired_gap(chute, chute).change_over(mm(5))
        with pytest.raises(TypeError, match="length"):
            line.change_over(5)  # type: ignore[arg-type]
    finally:
        on.close()


def _draw(name: str, *xy: tuple[float, float]) -> dict[str, object]:
    # Near the date line, with no coordinates shared between the banks of the bend.
    at = [position(179.99999, 42, meters(x), meters(y)) for x, y in xy]
    return {"id": name, "geometry": [[*xy, None] for xy in at]}


def test_walk_a_bend_and_a_stream_opening_from_a_point() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "chute": [
            _draw("A", (0, 0), (4, 0), (4, 4)),
            _draw("B", (3, 4), (3, 2), (3, 1), (0, 1)),
            _draw("C", (0, 0), (4, 0)),
            _draw("D", (0, 0), (4, 3)),
            _draw("E", (0, 1), (2, 1)),
            _draw("F", (0, 0), (16, 0)),
            _draw("G", (0, 0), (16, 4)),
        ],
    }
    on = Map.of_rows(PARK.schema, rows)
    try:
        a, b, c, d, e, left, right = _lines()
        bend = paired_gap(a, b)
        assert bend.at(meters(2)).value.count("m") == pytest.approx(math.sqrt(1.25), abs=0.0003)
        assert bend.max().value.count("m") == pytest.approx(math.sqrt(2), abs=0.0003)
        opening = paired_gap(c, d)
        assert opening.min().value == mm(0)
        assert opening.mean().count("m") == pytest.approx(1.5, abs=0.0002)
        assert opening.share_below(meters(1)) == pytest.approx(1 / 3, abs=0.0001)
        assert opening.max_rate() == pytest.approx(0.75, abs=0.0001)
        nearest = nearest_gap(c, d)
        assert nearest.min().value == mm(0)
        assert nearest.mean().count("m") == pytest.approx(1.2, abs=0.0002)
        assert nearest.max_rate() == pytest.approx(0.6, abs=0.0001)
        assert nearest.trim(meters(1)).min().value < mm(700) < opening.trim(meters(1)).min().value
        assert nearest.up_to(meters(12)).length() == nearest.length()
        assert nearest.up_to(meters(3)).trim(meters(1)).length() == meters(1)
        for invalid in [mm(0), mm(-1)]:
            with pytest.raises(NoVerdict):
                nearest.up_to(invalid)
        with pytest.raises(NoVerdict):
            nearest.first(meters(12))
        with pytest.raises(NoVerdict):
            nearest.up_to(meters(2)).trim(meters(1))
        with pytest.raises(NoVerdict):
            nearest_gap([], c)
        uneven = paired_gap(c, e)
        assert uneven.at(meters(2)).value.count("m") == pytest.approx(math.sqrt(2), abs=0.0003)
        assert uneven.max().value.count("m") == pytest.approx(math.sqrt(5), abs=0.0003)
        # The ninth question. The gap is s/4, so 1 to 3.4 m of the 1 to 11 m stretch counts.
        share = paired_gap(left, right).first(meters(12)).trim(meters(1)).share_below(mm(850))
        assert share == pytest.approx(0.24, abs=0.0001)
        with pytest.raises(NoVerdict):
            opening.first(meters(12)).trim(meters(1)).share_below(mm(850))
    finally:
        on.close()


def test_a_detour_and_an_unrelated_return_arm() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "chute": [
            _draw("A", (0, 0), (12, 0)),
            _draw("B", (0, 2), (2, 2), (2, 8), (4, 8), (4, 2), (9, 0.5), (12, 2)),
            _draw("C", (2, 0), (12, 0), (12, 6), (2, 6)),
            _draw("D", (2, 1), (11, 1), (11, 5), (1, 5), (1, 0.2), (2, 0.1), (0, 0.1), (0, 7), (2, 7)),
        ],
    }
    on = Map.of_rows(PARK.schema, rows)
    try:
        a, b, c, d = _lines()
        nearest = nearest_gap(a, b).min()
        assert nearest.after.count("m") == pytest.approx(9, abs=0.0003)
        assert nearest.value.count("m") == pytest.approx(0.5, abs=0.0003)
        assert nearest.at.distance_to(nearest.beside).count("m") == pytest.approx(0.5, abs=0.0003)
        assert paired_gap(a, b).min().value.count("m") == pytest.approx(1.344536, abs=0.0003)
        # The closest point to the start is the tip of the returning arm.
        pinch = nearest_gap(c, d).min()
        assert pinch.value.count("m") == pytest.approx(0.1, abs=0.0003)
        assert pinch.beside.distance_to(d.places()[5]) < mm(1)
        assert paired_gap(c, d).min().value.count("m") == pytest.approx(1, abs=0.0003)
    finally:
        on.close()


def test_swings_across_a_join_in_both_directions() -> None:
    # Each half of the climb is too small to count alone.
    points = [[i * 1000, 0, z] for i, z in enumerate([10, 0, 0, *range(1, 101), 100, 3, 0, 8])]
    rows = [
        {"id": "A", "geometry": points[:53]},
        {"id": "B", "geometry": points[52:][::-1]},
        {"id": "C", "geometry": points[::-1]},
    ]
    on = Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", "chute": rows})
    try:
        a, b, back = _lines()
        walk = heights([a, b])
        assert not walk.swings(mm(101))
        up, down = walk.swings(at_least=mm(100))
        assert [up.change, down.change] == [mm(100), mm(-100)]
        assert up.length == up.end.after - up.start.after
        assert [core.place_lon_ndeg(r.at._n) for r in (up.start, up.end, down.start, down.end)] == [
            2000,
            102000,
            103000,
            105000,
        ]
        for one, other in zip([up, down], reversed(heights(back).swings(mm(100))), strict=True):
            assert other.change + one.change == mm(0)
            assert other.start.at.distance_to(one.end.at) == mm(0)
            assert other.end.at.distance_to(one.start.at) == mm(0)
        for limit in [mm(0), mm(-1)]:
            with pytest.raises(ValueError, match="positive"):
                walk.swings(limit)
        for n in [math.inf, -math.inf, math.nan]:
            bad = mm(1)
            bad._base = n
            with pytest.raises(TypeError, match="finite"):
                walk.swings(bad)
    finally:
        on.close()


def test_swings_on_slices_and_gaps() -> None:
    rows = [
        _draw("A", (0, 0), (10, 0)),
        _draw("B", (0, 1), (0, 8), (10, 8), (10, 1)),
        _draw("C", (0, 2), (10, -2)),
    ]
    on = Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", "chute": rows})
    try:
        a, b, c = _lines()
        width = nearest_gap(a, b).trim(meters(1))
        up, down = width.swings(meters(3))
        assert up.start.after == meters(1)
        assert up.end.after == down.start.after == width.max().after
        assert up.end.value == width.max().value
        for gap in [paired_gap(a, c), nearest_gap(a, c)]:
            fall, rise = gap.trim(mm(500)).swings(meters(1))
            assert fall.end.after.count("m") == pytest.approx(5, abs=0.0003)
            assert fall.end.value == rise.start.value < mm(1)
        with pytest.raises(NoVerdict):
            heights(a).swings(mm(1))
        with pytest.raises(NoVerdict):
            width.first(meters(12)).swings(mm(1))
    finally:
        on.close()


def test_eight_parts_and_uneven_drawing() -> None:
    left = [(x, 0.0) for x in (0.0, 0.01, 0.04, 0.06, 0.15, 0.22, 0.5, 1.0, 10.0)]
    right = [(x, 0.5 + abs(x - 5) * 0.3) for x in (0.0, 5.0, 8.0, 9.0, 9.1, 9.2, 9.7, 9.9, 10.0)]
    rows = [_draw("A", *left), _draw("B", *right)]
    for bank, name in [(left, "L"), (right, "R")]:
        for i in range(8):
            pair = bank[i : i + 2]
            rows.append(_draw(f"{name}{i}", *(pair if i % 2 else reversed(pair))))
    on = Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", "chute": rows})
    try:
        a, b, *split = _lines()
        for measure in (nearest_gap, paired_gap):
            whole = measure(a, b)
            parts = measure(split[:8], split[8:][::-1])
            assert parts.min().value.count("m") == pytest.approx(0.5, abs=0.0003)
            assert parts.min().after.count("m") == pytest.approx(5, abs=0.0003)
            assert parts.min().value == whole.min().value
            assert parts.max().value == whole.max().value
            assert parts.mean() == whole.mean()
            assert parts.share_below(mm(850)) == whole.share_below(mm(850))
            assert parts.max_rate() == whole.max_rate()
        old = min(place.distance_to(b.nearest(place)) for place in a.places())
        assert old.count("m") == pytest.approx(1.7 / math.sqrt(1.09), abs=0.0003)
    finally:
        on.close()


def test_an_upright_has_no_stretch_or_single_slope() -> None:
    on = Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", "chute": [{"id": "A", "geometry": [[0, 0, 0], [0, 0, 800]]}]})
    try:
        assert not _lines()
        assert on.findings[0]["rule"] == "schema.geometry"
    finally:
        on.close()


def test_moving_the_other_bank_changes_the_finding() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "net": [],
        "post": [{"id": "P", "geometry": [0, 0]}],
        "slide": [
            {"id": "A", "geometry": [[0, 0], [40000, 0]], "posts": ["P"]},
            {"id": "B", "geometry": [[0, 20000], [40000, 20000]], "posts": ["P"]},
        ],
    }
    live = Live(Map.of_rows(PARK.schema, rows), [PARK.rule("post.passage")])
    try:
        assert not live.outcome().findings
        live.change(
            {"crs": "OGC:CRS84", "slide": [{"id": "B", "geometry": [[0, -20000], [40000, 20000]], "posts": ["P"]}]}
        )
        assert [f["measured"] for f in live.outcome().findings] == [0]
    finally:
        live.on.close()


def _bits() -> list[str]:
    on = Map.of_rows(PARK.schema, ROWS)
    try:
        a, b, _ = _lines()
        values = []
        above, height = height_above(a, b), heights(a)
        changes = [p.change_over(mm(200)) for p in (above, height)]
        changes.append(changes[-1].change_over(mm(200)))
        for p in (paired_gap(a, b), above, height, nearest_gap(a, b), *changes):
            part = p.first(meters(4)).trim(mm(125))
            values.extend([part.mean().count("um"), part.max_rate(), part.share_below(mm(1450)), part.rate_at(mm(300))])
            for r in [part.min(), part.max(), part.at(mm(300)), *part.readings()]:
                values.extend([r.value.count("um"), r.after.count("um")])
                for place in (r.at, r.beside):
                    values.extend([core.place_lat_ndeg(place._n), core.place_lon_ndeg(place._n)])
            for swing in part.swings(at_least=mm(100)):
                values.extend([swing.change.count("um"), swing.length.count("um")])
                for r in (swing.start, swing.end):
                    values.extend([r.value.count("um"), r.after.count("um")])
                    for place in (r.at, r.beside):
                        values.extend([core.place_lat_ndeg(place._n), core.place_lon_ndeg(place._n)])
        return [struct.pack(">d", v).hex() for v in values]
    finally:
        on.close()


if __name__ == "__main__":
    print(json.dumps([ROWS, _bits()]))
