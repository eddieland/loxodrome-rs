"""Small park drawings for contact along a line. Coordinates are nanodegrees."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

import pytest
from loxodrome.rules import Profile, core, mm, nearest_gap, paired_gap
from loxodrome.rules.load import schema_at
from loxodrome.rules.run import Map

PARK = schema_at(Path("tests/park"))
Line = list[list[int]]


@contextmanager
def _gap(a: Line, b: Line, *, nearest: bool = False) -> Iterator[Profile]:
    rows = {"crs": "OGC:CRS84", "slide": [{"id": "A", "geometry": a}, {"id": "B", "geometry": b}]}
    with closing(Map.of_rows(PARK, rows)):
        slide = PARK.module.Slide
        left, right = [slide(n) for n in core.things(PARK.kinds.index(slide))]
        yield nearest_gap(left, right) if nearest else paired_gap(left, right)


def _known(reason: str) -> pytest.MarkDecorator:
    return pytest.mark.xfail(reason=reason, raises=AssertionError, strict=True)


# Keep the working neighbours of the failures. A different choice of where
# to round can recover one contact while losing another.
@pytest.mark.parametrize("east", [0, 1])
def test_paired_crossing_halfway_along_the_middle_edge(east: int) -> None:
    a = [[x + east, 0] for x in (-18, -3, 3, 18)]
    b = [[-3 + east, 2], [3 + east, -2]]
    with _gap(a, b) as p:
        assert p.min().value == p.at(p.length() / 2).value == mm(0)


def test_nearest_prefix_includes_the_midpoint() -> None:
    with _gap([[-30, 0], [-22, 0], [22, 0], [30, 0]], [[0, -1], [0, 1]], nearest=True) as p:
        assert p.first(p.length() / 2).min().value == mm(0)


def test_read_back_the_shared_vertex_on_mirrored_banks() -> None:
    a = [[0, 8], [1, 8], [2, 0], [3, 8]]
    with _gap(a, [[x, -y] for x, y in a]) as p:
        assert p.at(p.min().after).value == p.min().value == mm(0)


def test_one_forty_ninth_at_the_trim_boundary() -> None:
    with _gap([[0, 0], [1000, 0]], [[0, 148], [1000, -7104]]) as p:
        assert p.trim(p.length() / 49).min().value == mm(0)


def test_paired_rate_looks_forward_except_at_the_end() -> None:
    with _gap([[0, 0], [3, 0]], [[0, 1], [3, -14]]) as p:
        at = p.min().after
        assert p.rate_at(at) > 0
        assert p.first(at).rate_at(at) < 0


@_known("Equal eastings and opposite northings meet at 221/332 of both edges.")
def test_paired_crossing_is_zero() -> None:
    with _gap([[0, 0], [3, 0]], [[0, 2], [3, -1]]) as p:
        assert p.min().value == mm(0)


@_known("Both components of the displacement vanish at 3/11, inside the middle five sevenths.")
def test_diagonal_contact_inside_a_trim() -> None:
    with _gap([[0, 0], [5008, 0]], [[939, 303], [2504, -808]]) as p:
        assert p.trim(p.length() / 7).min().value == mm(0)


@_known("The displacement segment misses the origin even though the two floating products tie.")
def test_paired_near_miss_stays_positive() -> None:
    # The end displacements (556597451, 552871600) and
    # (-1066446017, -1059307251) in µm have determinant −1 µm².
    with _gap([[0, 0], [8247337, -14837890]], [[5000000, 5000002], [-1332711, -24417942]]) as p:
        assert p.min().value > mm(0)


@_known("Northings are in the ratio 1 to −48. The whole walk loses the zero kept by the trim.")
def test_one_forty_ninth_on_the_whole_walk() -> None:
    with _gap([[0, 0], [1000, 0]], [[0, 148], [1000, -7104]]) as p:
        assert p.min().value == mm(0)


@_known("The trimmed minimum moves one step past the cut. Reading it on the original gives a gap.")
def test_one_forty_ninth_read_back_on_the_whole_walk() -> None:
    with _gap([[0, 0], [1000, 0]], [[0, 148], [1000, -7104]]) as p:
        r = p.trim(p.length() / 49).min()
        assert p.at(r.after).value == r.value == mm(0)


@_known("The paired contact at one third belongs to the closed start of the section.")
def test_trim_includes_the_first_third_boundary() -> None:
    with _gap([[0, 0], [33178, 0]], [[0, 101], [33178, -202]]) as p:
        assert p.trim(p.length() / 3).min().value == mm(0)


@_known("The nearest minimum at one fifth is zero, but its reported station reads positive.")
def test_read_back_the_nearest_fifth() -> None:
    with _gap([[0, 0], [19093, 0]], [[0, 101], [19093, -404]], nearest=True) as p:
        assert p.at(p.min().after).value == mm(0)


@_known("The full walk reports a station one step beyond the midpoint already included by first().")
def test_shortening_does_not_move_the_nearest_midpoint() -> None:
    with _gap([[-30, 0], [-22, 0], [22, 0], [30, 0]], [[0, -1], [0, 1]], nearest=True) as p:
        assert p.min().after == p.first(p.length() / 2).min().after


@_known("The vertical line bisects the middle projected edge at 557 µm east of the start.")
def test_short_nearest_prefix_includes_the_midpoint() -> None:
    with _gap([[-5, 0], [-3, 0], [3, 0], [5, 0]], [[0, -1], [0, 1]], nearest=True) as p:
        assert p.first(p.length() / 2).min().value == mm(0)


@_known("The two halves have equal chord lengths. Cutting at halfway excludes their shared vertex.")
def test_paired_prefix_includes_the_middle_vertex() -> None:
    a = [[-10, 1], [-9, 1], [0, 0], [9, 1], [10, 1]]
    with _gap(a, [[x, -y] for x, y in a]) as p:
        assert p.first(p.length() / 2).min().value == mm(0)


@_known("The nearest distance increases immediately after the crossing. The rate takes the incoming sign.")
def test_nearest_rate_looks_forward_at_contact() -> None:
    with _gap([[0, 0], [3, 0]], [[0, 1], [3, -14]], nearest=True) as p:
        assert p.rate_at(p.min().after) > 0


@_known("Reading the nearest crossing at its own distance gives a positive residual.")
def test_spot_at_the_nearest_minimum() -> None:
    with _gap([[0, 0], [3, 0]], [[0, 1], [3, -14]], nearest=True) as p:
        assert p.at(p.min().after).value == p.min().value == mm(0)


@_known("A prefix ending at the reported nearest minimum loses the crossing.")
def test_first_ends_at_the_nearest_minimum() -> None:
    with _gap([[0, 0], [3, 0]], [[0, 1], [3, -14]], nearest=True) as p:
        assert p.first(p.min().after).min().value == mm(0)


@_known("After trimming away the common start, the interior crossing reads positive on the original walk.")
def test_read_back_the_remaining_crossing() -> None:
    with _gap([[1, 597], [594, 596], [0, 0]], [[297, 298], [1, 597], [-3, 3]], nearest=True) as p:
        r = p.trim(p.length() / 8).min()
        assert p.at(r.after).value == r.value == mm(0)


# These cases can start passing independently of the paired and cut cases.
# Keep them visible when running the suite against the original tip search.
@pytest.mark.xfail(raises=AssertionError, reason="The switch at a tip near the end of a long walk misses zero.")
def test_long_walk_reaches_the_tip() -> None:
    with _gap([[0, 0], [15891252, 0]], [[15819531, 0], [7474, 9528431]], nearest=True) as p:
        assert p.min().value == mm(0)


@pytest.mark.xfail(raises=AssertionError, reason="One step east, the same tip stays nearest through the midpoint.")
def test_nearest_midpoint_one_step_east() -> None:
    with _gap([[1, 0], [595, 596]], [[298, 298], [2, 597], [-2, 3]], nearest=True) as p:
        assert p.trim(p.length() / 8).min().value == mm(0)


@pytest.mark.xfail(raises=AssertionError, reason="The later contact at 27 hides the first one at 1.")
def test_first_of_two_tips() -> None:
    with _gap([[0, 0], [27, 0]], [[1, 0], [27, 1], [27, 0]], nearest=True) as p:
        # The projected eastings are 0, 111 and 3006 µm.
        assert p.min().after.part_of(p.length()) == pytest.approx(111 / 3006)
