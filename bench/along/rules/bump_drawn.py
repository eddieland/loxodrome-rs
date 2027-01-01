from loxodrome.rules import AtMost, Length, Measured, heights, mm, rule

from bench.along.kinds import Stream


@rule(
    "bump.drawn",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def bump_drawn(stream: Stream) -> Measured:
    """Height above the chord at drawn centres only."""
    line = heights(stream.left)
    last = line.length() - mm(200)
    worst, top = mm(0), mm(0)
    for bend in line.readings():
        s = bend.after
        if mm(200) <= s <= last:
            stray = bend.value - (line.at(s - mm(200)).value + line.at(s + mm(200)).value) / 2
            if stray > worst:
                worst, top = stray, s
    return Measured(worst).at(line.at(top).at)
