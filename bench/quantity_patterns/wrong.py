"""Mistakes in a rule about the park. Never run.

Both checkers have to refuse each line marked `wrong` and no other. They let
`missed` through. The types of `max` and `sum` in Python ask only whether a
value can be compared or added at all, and `==` of today's `Length` takes any
object, also from the right. The compiler refuses all three.
"""

from loxodrome.rules import AtMost, Length, check, mm

from bench.quantity_patterns.patterns import Angle, Bearing, Height, Slope


def heights(end: Height, top: Height, sand: Length, way: Bearing, max_fall_mm: AtMost[Length]) -> None:
    """A height is above the datum. A fall is between two heights."""
    check(end <= max_fall_mm)  # wrong
    print(end * 2)  # wrong
    print(end + top)  # wrong
    print(sand - end)  # wrong
    print(end < sand)  # wrong
    print(abs(end))  # wrong
    print(end == sand)  # missed
    print(end == way)  # wrong
    print(max(end, mm(0)))  # missed
    print(sum([end, top], mm(0)))  # missed
    check(top - end <= max_fall_mm)


def bearings(before: Bearing, after: Bearing, max_turn_deg: AtMost[Angle]) -> None:
    """A bearing is a direction. A turn is between two bearings."""
    print(before - after)  # wrong
    print(before < after)  # wrong
    print(before + after)  # wrong
    print(max(before, after))  # wrong
    check(after <= max_turn_deg)  # wrong
    print(before.turn_to(359.0))  # wrong
    check(abs(before.turn_to(after)) <= max_turn_deg)


def slopes(steepest: Slope, share: float, tilt: Angle, max_grade_mm_per_m: AtMost[Slope], run: Length) -> None:
    """A slope, a share and an angle are three things, although none has a dimension."""
    check(share <= max_grade_mm_per_m)  # wrong
    check(tilt <= max_grade_mm_per_m)  # wrong
    print(steepest + share)  # wrong
    print(steepest < 0.05)  # wrong
    print(steepest * run)  # wrong
    print(steepest.over(run))
    check(steepest <= max_grade_mm_per_m)


def today(end: Length, sand: Length, before: float, after: float, share: float, max_fall_mm: AtMost[Length]) -> None:
    """The same mistakes with a length and bare numbers. Nobody refuses them."""
    check(end <= max_fall_mm)
    print(end * 2 - sand)
    print(abs(after - before), before < after)
    print(round(share * 1000) <= 50)
