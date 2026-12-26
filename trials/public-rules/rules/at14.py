from cases import O, Sketch
from kinds import Block
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import overlap


@rule("trial.at14", version=1, limit=AtMost("max_violations"))
def at14(seed: Block) -> Measured:
    """Only the lowest numbered part reports a floating building component."""
    minimum = seed.base_m
    if minimum is None:
        raise NoVerdict("missing_value", "base_m")
    if minimum <= 0:
        return Measured.nothing()
    queue = [seed]
    i = 0
    while i < len(queue):
        part = queue[i]
        i += 1
        base = part.base_m
        if base is None:
            return Measured(0)
        for other in part.neighbors:
            if other in queue:
                continue
            floor = other.base_m
            bottom = 0.0 if floor is None else floor
            if part.top_m < bottom or other.top_m < base:
                continue
            if overlap(part.footprint, other.footprint) > 0:
                if bottom <= 0 or other.node < seed.node:
                    return Measured(0)
                queue.append(other)
    return Measured(1)


def _blocks(name: str, parts: list[tuple[float, float | None, float]], *expect: Expected) -> Example:
    s = Sketch()
    for i, (x, base, top) in enumerate(parts):
        area = s.polygon([(x, 0), (x + 4, 0), (x + 4, 4), (x, 4)])
        others = [str(j) for j in range(len(parts)) if i != j]
        s.rows.append(draw(Block, str(i), [O], node=i, base_m=base, top_m=top, footprint=area, neighbors=others))
    return Example(name, s.rows, *expect)


_FLOAT = fails("0", 1, at=O)
EXAMPLES = [
    _blocks("G Closed Z contact", [(0, 4, 6), (2, 0, 4)]),
    _blocks("B Height gap", [(0, 4, 6), (2, 0, 3.99)], _FLOAT),
    _blocks("M No minimum", [(0, None, 6), (2, 0, 4)], no_verdict("0", "missing_value")),
    _blocks("Touching only in plan", [(0, 4, 6), (4, 0, 5)], _FLOAT),
    _blocks("Indirect support", [(0, 4, 6), (2, 2, 4), (5, 0, 2)]),
    _blocks("One report per component", [(0, 4, 6), (2, 2, 4), (5, 1, 2)], _FLOAT),
    _blocks("Missing neighbor defaults to ground", [(0, 4, 6), (2, None, 4)], no_verdict("1", "missing_value")),
]
