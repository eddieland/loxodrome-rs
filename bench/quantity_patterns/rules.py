"""Bodies of park rules as today and with the patterns, on numbers worked out by hand. `check.py` runs it."""

from loxodrome.rules import AtMost, Checked, Length, check, meters, mm

from bench.quantity_patterns.patterns import NORTH, Angle, Bearing, Height, Slope, slope


def ends_today(end: Length, sand: Length, is_wet: bool) -> Length:
    """As in `chute.ends`. It doubles a height above the datum."""
    if is_wet:
        end = end * 2
    return max(end - sand, mm(0))


def ends_with(end: Height, ground: Height, sand: Length, is_wet: bool) -> Length:
    """Only the drop can be doubled, so the rule has to ask for the ground."""
    drop = end - ground
    if is_wet:
        drop = drop * 2
    return max(drop - sand, mm(0))


def shade_today(whole: float) -> float:
    """What anybody writes first with two bare directions."""
    return abs(whole - 0.0)


def shade_with(whole: Bearing) -> Angle:
    """As in `chute.shade`, the turn from north to either side."""
    return abs(NORTH.turn_to(whole))


def steep_today(fall: Length, run: Length) -> int:
    """As in `chute.grade`. The unit is only in the name of the limit."""
    return round(fall.count("mm") / run.count("m"))


def steep_with(fall: Length, run: Length) -> Slope:
    """The reading says what it is."""
    return slope(fall, run)


def judged(
    chute: tuple[Height, Height],
    run: Length,
    heading: Bearing,
    max_fall_mm: AtMost[Length],
    max_turn_deg: AtMost[Angle],
    max_grade_mm_per_m: AtMost[Slope],
) -> list[Checked]:
    """Every reading finds the limit of its own kind."""
    top, end = chute
    return [
        check(top - end <= max_fall_mm),
        check(shade_with(heading) <= max_turn_deg),
        check(steep_with(top - end, run) <= max_grade_mm_per_m),
    ]


def examples() -> None:
    """Each number is worked out by hand."""
    for hill in (meters(0), meters(100)):
        end, ground = mm(200) + hill, mm(0) + hill
        assert ends_with(Height(end), Height(ground), mm(200), True) == mm(200)
    assert ends_today(mm(200), mm(200), True) == mm(200)
    assert ends_today(mm(200) + meters(100), mm(200), True) == mm(200_200)

    assert Height(mm(300)) + mm(20) - Height(mm(300)) == mm(20)
    assert Height(mm(300)) - mm(20) == Height(mm(280))
    assert max(Height(mm(3)), Height(mm(5))) == Height(mm(5))

    west_of_north = Bearing(Angle(359, "deg"))
    assert shade_today(359.0) == 359.0
    assert shade_with(west_of_north) == Angle(1, "deg")
    assert west_of_north.turn_to(Bearing(Angle(1, "deg"))) == Angle(2, "deg")
    assert NORTH.turn_to(Bearing(Angle(180, "deg"))) == Angle(180, "deg")
    assert Bearing(Angle(180, "deg")).turn_to(NORTH) == Angle(180, "deg")
    assert west_of_north + Angle(2, "deg") == Bearing(Angle(1, "deg"))
    assert Bearing(Angle(360, "deg")) == NORTH == Bearing(Angle.of_base(-1e-20))

    assert steep_today(mm(50), meters(1)) == 50
    assert steep_with(mm(50), meters(1)) == Slope(5, "pct")
    assert Slope(5, "pct").over(meters(2)) == mm(100)

    limits = (
        AtMost[Length]("max_fall_mm", Length),
        AtMost[Angle]("max_turn_deg", Angle),
        AtMost[Slope]("max_grade_mm_per_m", Slope),
    )
    chute = (Height(mm(2000)), Height(mm(300)))
    assert len(judged(chute, meters(2), west_of_north, *limits)) == 3


if __name__ == "__main__":
    examples()
