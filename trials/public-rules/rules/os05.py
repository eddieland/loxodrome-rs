from cases import BAD, GAP, XY, R, Sketch
from kinds import Pitch
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import covers_segment, position


@rule("trial.os05", version=1, limit=AtMost("max_violations"))
def os05(pitch: Pitch) -> Measured:
    """A single valid camp or caravan site covers the whole pitch."""
    points = pitch.path.vertices
    if len(points) == 0:
        raise NoVerdict("too_short", pitch)
    for point in points:
        _xy = point.x_m, point.y_m
    for site in pitch.sites:
        if site.valid and site.site in ("camping", "caravan"):
            inside = True
            for p in points:
                if position(site, p.x_m, p.y_m) < 0:
                    inside = False
            if inside:
                for a, b in zip(points, points[1:]):
                    if not covers_segment(site, a, b):
                        inside = False
            if inside:
                return Measured(0)
    return Measured(1)


def _pitch(
    name: str, points: list[XY], *expect: Expected, hole: bool = False, split: bool = False, site: str = "camping"
) -> Example:
    s = Sketch()
    if split:
        sites = [s.polygon([(x, 0), (x + 2, 0), (x + 2, 4), (x, 4)]) for x in (0, 2)]
    else:
        holes = [[(1, 1), (3, 1), (3, 3), (1, 3)]] if hole else []
        sites = [s.polygon(R, *holes, site=site)]
    return s.case(name, Pitch, *expect, path=s.chain(points), sites=sites)


EXAMPLES = [
    _pitch("G Border point", [(0, 2)]),
    _pitch("B Outside end", [(1, 2), (5, 2)], BAD),
    _pitch("M Missing end", [(1, 2), (None, None)], GAP),
    _pitch("Cross a hole", [(0, 2), (4, 2)], BAD, hole=True),
    _pitch("Along a hole boundary", [(0, 1), (4, 1)], hole=True, site="caravan"),
    _pitch("No combination of sites", [(1, 2), (3, 2)], BAD, split=True),
    _pitch("Wrong site type", [(1, 2)], BAD, site="park"),
    _pitch("Unknown pitch even without a qualifying site", [(None, 2)], GAP, site="park"),
    _pitch("Empty pitch", [], no_verdict("Q", "too_short")),
]
