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
    Example("Both chutes cross at the same height", _pair(0, staffed=False)),
]
