from cases import XY, O, Sketch
from kinds import Mailbox, Official, PostalRef
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import distance


@rule("trial.os21", version=1, limit=AtMost("max_violations"))
def os21(box: Mailbox) -> Measured:
    """Suggest the nearest unmatched official entry within 50 m."""
    entries = box.register
    code = box.code
    if code is not None and len(code.entries) > 0:
        return Measured.nothing()
    best = 50.0
    winner: Official | None = None
    for entry in entries:
        ref = entry.code
        if ref is not None and len(ref.boxes) > 0:
            continue
        d = distance(box.spot, entry.spot)
        if d < best or (winner is None and d == best):
            winner, best = entry, d
    if winner is not None:
        winner.name_in_finding()
        return Measured(1)
    return Measured(0)


def _post(name: str, points: list[XY] | None, *expect: Expected, matched: bool = False, reuse: bool = False) -> Example:
    s = Sketch()
    entries = []
    for i, xy in enumerate(points or []):
        key = f"p{i}"
        entries.append(key)
        s.rows.append(draw(Official, key, spot=s.vertex(xy), code="ref" if matched and i == 0 else None))
    if matched or reuse:
        s.rows.append(
            draw(
                Mailbox,
                "8",
                [O],
                spot=s.vertex((100, 0) if matched else O),
                register=entries,
                code="ref" if matched else None,
            )
        )
    if matched:
        s.rows.append(draw(PostalRef, "ref", boxes=["8"], entries=["p0"]))
    s.rows.append(
        draw(Mailbox, "7", [O], spot=s.vertex(O), code=None, **({} if points is None else {"register": entries}))
    )
    return Example(name, s.rows, *expect)


_BAD = fails("7", 1, at=O)
EXAMPLES = [
    _post("G Beyond range", [(51, 0)]),
    _post("B Closed radius", [(30, 40)], _BAD),
    _post("M No register", None, no_verdict("7", "missing_link")),
    _post("Remote match removes nearest", [(1, 0)], matched=True),
    _post("Next eligible candidate", [(1, 0), (20, 0)], _BAD, matched=True),
    _post("Two suggestions may reuse one entry", [(1, 1)], _BAD, fails("8", 1, at=O), reuse=True),
    _post("Known empty", []),
]
