from kinds import LateralLane, LateralLink
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Drawn


@rule("trial.ll10", version=1, each=LateralLane.immediate, limit=AtMost("max_unreturned"))
def ll10(source: LateralLane, outgoing: LateralLink) -> Measured:
    """The neighbor's first link on the opposite side leads back to the source lanelet."""
    neighbor = outgoing.target
    side = outgoing.side
    # Both adjacency and lane change qualify. Keep the query order across both.
    for back in neighbor.immediate:
        if back.side != side:
            if back.target == source:
                return Measured(0)
            break
    neighbor.name_in_finding()
    return Measured(1).at(source.place()).show(neighbor=neighbor.place())


def _lane(number: int, *links: str) -> Drawn:
    return draw(LateralLane, str(number), [(3 * number, 0)], immediate=list(links))


def _link(label: str, side: str, target: int, movement: str = "adjacent") -> Drawn:
    return draw(LateralLink, label, [], side=side, target=str(target), movement=movement)


LEFT = _link("L", "left", 2)
RIGHT = _link("R", "right", 1)

EXAMPLES = [
    Example("G. Reciprocal adjacency", [_lane(1, "L"), LEFT, _lane(2, "R"), RIGHT]),
    Example(
        "B. The neighbor has no return link",
        [_lane(1, "L"), LEFT, _lane(2)],
        fails("1/L", 1, at=(3, 0), neighbor=(6, 0)),
    ),
    Example("M. No outgoing links supplied", [draw(LateralLane, "1", [(3, 0)])], no_verdict("1", "missing_link")),
    Example(
        "A right lane change returns by adjacency",
        [_lane(1, "L"), LEFT, _lane(2, "R"), _link("R", "right", 1, "lane_change")],
    ),
    Example(
        "Two links on the same side fail independently",
        [_lane(1, "L"), LEFT, _lane(2, "A"), _link("A", "left", 1)],
        fails("1/L", 1, at=(3, 0), neighbor=(6, 0)),
        fails("2/A", 1, at=(6, 0), neighbor=(3, 0)),
    ),
    Example(
        "A return in second place is too late",
        [
            _lane(1, "L"),
            LEFT,
            _lane(2, "A", "R"),
            _link("A", "right", 3, "lane_change"),
            RIGHT,
            _lane(3, "B"),
            _link("B", "left", 2),
        ],
        fails("1/L", 1, at=(3, 0), neighbor=(6, 0)),
    ),
    Example(
        "A same-side link does not hide the first opposite-side link",
        [
            _lane(1, "L"),
            LEFT,
            _lane(2, "A", "R"),
            _link("A", "left", 3),
            RIGHT,
            _lane(3, "B"),
            _link("B", "right", 2),
        ],
    ),
    Example(
        "Only the right neighbor fails to return",
        [_lane(1, "L", "A"), LEFT, _link("A", "right", 3), _lane(2, "R"), RIGHT, _lane(3)],
        fails("1/A", 1, at=(3, 0), neighbor=(9, 0)),
    ),
    Example("The target lane is unknown", [_lane(1, "L"), LEFT], no_verdict("1", "missing_thing")),
    Example(
        "The neighbor's links are unknown",
        [_lane(1, "L"), LEFT, draw(LateralLane, "2", [(6, 0)])],
        no_verdict("1", "missing_link"),
        no_verdict("2", "missing_link"),
    ),
]
