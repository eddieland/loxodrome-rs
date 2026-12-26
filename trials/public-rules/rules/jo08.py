from cases import O
from kinds import Stream
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Expected


@rule(
    "trial.jo08",
    version=1,
    limit=AtMost("max_component"),
)
def jo08(start: Stream) -> Measured:
    """Report each nontrivial strong component at its lowest node number."""
    forward = _reach(start, True)
    backward = _reach(start, False)
    count = 0
    for point in forward:
        if point in backward:
            if point.node < start.node:
                return Measured.nothing()
            point.name_in_finding()
            count += 1
    return Measured(count)


def _reach(start: Stream, down: bool) -> list[Stream]:
    queue = [start]
    i = 0
    while i < len(queue):
        here = queue[i]
        i += 1
        links = here.outgoing if down else here.incoming
        for other in links:
            if other not in queue:
                queue.append(other)
    return queue


def _water(name: str, paths: list[list[int]], *expect: Expected, classified: bool = True) -> Example:
    ids = sorted({v for path in paths for v in path})
    edges = [(a, b) for path in paths for a, b in zip(path, path[1:])]
    rows = []
    for v in ids:
        links = {"incoming": [str(a) for a, b in edges if b == v], "outgoing": [str(b) for a, b in edges if a == v]}
        rows.append(draw(Stream, str(v), [O], node=v, **(links if classified else {})))
    return Example(name, rows, *expect)


_TWO = fails("1", 2, at=O)
EXAMPLES = [
    _water("G Downstream", [[1, 2, 3]]),
    _water("B Return", [[1, 2, 1]], _TWO),
    _water(
        "M No class", [[1, 2, 1]], no_verdict("1", "missing_link"), no_verdict("2", "missing_link"), classified=False
    ),
    _water("Self loop", [[1, 1]]),
    _water("Two cycles with a one-way bridge", [[1, 2, 1, 3, 4, 3]], _TWO, fails("3", 2, at=O)),
    _water("Maximal figure eight", [[3, 2, 3], [1, 2, 1]], fails("1", 3, at=O)),
    _water("Parallel edges", [[1, 2], [1, 2]]),
]
