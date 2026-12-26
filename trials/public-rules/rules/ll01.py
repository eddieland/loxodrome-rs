from kinds import StoredPath, StoredPoint
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Drawn


@rule("trial.ll01", version=1, limit=AtMost("max_repeats"))
def ll01(path: StoredPath) -> Measured:
    """A line or ring never stores the same point twice in succession."""
    refs = path.refs
    for before, after in zip(refs, refs[1:]):
        if before == after:
            after.name_in_finding()
            return Measured(1).at(after.place())
    return Measured(0)


def _path(*refs: str) -> Drawn:
    return draw(StoredPath, "P", [], refs=list(refs))


ONE = draw(StoredPoint, "1", [(0, 0)])
TWO = draw(StoredPoint, "2", [(3, 0)])
THREE = draw(StoredPoint, "3", [(0, 4)])

EXAMPLES = [
    Example("G. A nonadjacent revisit", [_path("1", "2", "1"), ONE, TWO]),
    Example("B. A repeated start", [_path("1", "1", "2"), ONE, TWO], fails("P", 1, at=(0, 0))),
    Example("M. Unresolved middle reference", [_path("1", "?", "2"), ONE, TWO], no_verdict("P", "missing_thing")),
    Example("A stored ring has no implicit closing pair", [_path("1", "2", "3", "1"), ONE, TWO, THREE]),
    Example(
        "Two different points at the same place",
        [_path("1", "4"), ONE, draw(StoredPoint, "4", [(0, 0)])],
    ),
    Example(
        "Only the first repeat in a run and a later pair",
        [_path("1", "2", "2", "2", "1", "1"), ONE, TWO],
        fails("P", 1, at=(3, 0)),
    ),
    Example("An explicit repeat at the end", [_path("1", "2", "2"), ONE, TWO], fails("P", 1, at=(3, 0))),
    Example("One reference cannot repeat", [_path("1"), ONE]),
    Example("Nobody supplied the sequence", [draw(StoredPath, "P", [])], no_verdict("P", "missing_link")),
]
