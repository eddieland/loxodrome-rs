from cases import XY, O, Sketch
from kinds import Survey
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import same


@rule("trial.kr01", version=1, limit=AtMost("max_violations"))
def kr01(row: Survey) -> Measured:
    """Coincident nodes need distinct elevation texts."""
    p = row.location
    ids: list[int] = []
    tags: list[str] = []
    for other in row.peers:
        q = other.location
        if same(p, q) and q.node not in ids:
            if q.node < p.node:
                return Measured.nothing()
            ids.append(q.node)
            tag = other.elevation
            if tag is not None and tag not in tags:
                tags.append(tag)
    if len(ids) >= 2 and len(tags) < len(ids):
        return Measured(1)
    return Measured(0)


def _group(name: str, tags: list[str | None], *expect: Expected, last: XY = O) -> Example:
    s = Sketch()
    ids = ["3", "7", "11"][: len(tags)]
    for i, key in enumerate(ids):
        xy = last if i == len(ids) - 1 else O
        peers = ids if None not in last else ([key] if key == ids[-1] else ids[:-1])
        s.rows.append(draw(Survey, key, [O], location=s.vertex(xy, int(key)), elevation=tags[i], peers=peers))
    return Example(name, s.rows, *expect)


_BAD = fails("3", 1, at=O)
EXAMPLES = [
    _group("G Different spellings", ["5", "5.0"]),
    _group("B One absent", ["5", None], _BAD),
    _group("M Easting unknown", ["5", None], no_verdict("7", "missing_value"), last=(None, 0)),
    _group("One node without a tag", [None]),
    _group("Only the smallest ID reports", ["2", "1", "2"], _BAD),
    _group("No snap tolerance", ["5", "5"], last=(0.000001, 0)),
]
