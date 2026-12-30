"""Profiles in plain Python. tests/along.mjs compares the bits with the page."""

import json
import math
import struct
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import NoVerdict, core, height_above, heights, meters, mm, nearest_gap, paired_gap, position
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


def _draw(name: str, *xy: tuple[float, float]) -> dict[str, object]:
    # Near the date line, with no coordinates shared between the banks of the bend.
    at = [position(179.99999, 42, meters(x), meters(y)) for x, y in xy]
    return {"id": name, "geometry": [[*xy, None] for xy in at]}


def test_switch_maps_with_the_same_line_numbers() -> None:
    def rows(gap: float) -> dict[str, object]:
        return {"crs": "OGC:CRS84", "chute": [_draw("A", (0, 0), (4, 0)), _draw("B", (0, gap), (4, gap))]}

    with closing(Map.of_rows(PARK.schema, rows(1))) as first, closing(Map.of_rows(PARK.schema, rows(2))) as second:
        for on, gap in [(first, 1), (second, 2), (first, 1)]:
            on.use()
            a, b = _lines()
            for reader in (b, a):
                core.begin(reader._n, -1)
                assert paired_gap(a, b).mean().count("m") == pytest.approx(gap, abs=0.0003)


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
        for p in (paired_gap(a, b), height_above(a, b), heights(a), nearest_gap(a, b)):
            part = p.first(meters(4)).trim(mm(125))
            values.extend([part.mean().count("um"), part.max_rate(), part.share_below(mm(1450)), part.rate_at(mm(300))])
            for r in [part.min(), part.max(), part.at(mm(300)), *part.readings()]:
                values.extend([r.value.count("um"), r.after.count("um")])
                for place in (r.at, r.beside):
                    values.extend([core.place_lat_ndeg(place._n), core.place_lon_ndeg(place._n)])
        for reader in (a, b):
            core.begin(reader._n, -1)
            for p in (paired_gap(a, b), height_above(a, b), heights(a)):
                values.extend([p.mean().count("um"), core.along_steps(), p.max_rate(), core.along_steps()])
        return [struct.pack(">d", v).hex() for v in values]
    finally:
        on.close()


if __name__ == "__main__":
    print(json.dumps([ROWS, _bits()]))
