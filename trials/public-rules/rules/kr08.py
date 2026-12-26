from cases import BAD, O
from kinds import JunctionNode, Road
from loxodrome.rules import AtMost, Example, Measured, draw, no_verdict, rule
from loxodrome.rules.rule import Expected


@rule("trial.kr08", version=1, limit=AtMost("max_violations"))
def kr08(road: Road) -> Measured:
    """Every nonseed road belongs to the bidirectional seed component."""
    if road.seed or road.mode != "road":
        return Measured.nothing()
    queue = [road]
    i = 0
    while i < len(queue):
        current = queue[i]
        i += 1
        for point in current.path:
            for other in point.ways:
                if other.seed:
                    return Measured(0)
                if other.mode in ("road", "ferry", "parking") and other not in queue:
                    queue.append(other)
    return Measured(1)


def _roads(name: str, path: str, *expect: Expected, via: str = "", bridge: str = "23") -> Example:
    paths = {"S": "12", "Q": path}
    if via:
        paths["V"] = bridge
    rows = [draw(Road, k, [O], seed=k == "S", mode=via if k == "V" else "road", path=list(p)) for k, p in paths.items()]
    for n in sorted(set("".join(paths.values())) - {"?"}):
        rows.append(draw(JunctionNode, n, ways=[k for k, p in paths.items() if n in p]))
    return Example(name, rows, *expect)


EXAMPLES = [
    _roads("G Connected", "23"),
    _roads("B Separate", "34", BAD),
    _roads("M Unresolved", "?4", no_verdict("Q", "missing_thing")),
    _roads("Interior join on ferry", "435", via="ferry"),
    _roads("Parking in reverse", "43", via="parking", bridge="32"),
    _roads("Path is not a road", "34", BAD, via="footpath"),
    _roads("Disconnected loop", "343", BAD),
]
