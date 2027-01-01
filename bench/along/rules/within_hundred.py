from loxodrome.rules import AtMost, Length, Measured, heights, m, mm, rule

from bench.along.kinds import Stream


@rule(
    "within.hundred",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def within_hundred(stream: Stream) -> Measured:
    """Greatest fall between places at most 100 meters apart."""
    line = heights(stream.left)
    worst, top = mm(0), mm(0)
    for bend in line.readings():
        for start in (bend.after, bend.after - m(100)):
            if mm(0) <= start < line.length():
                low = line.between(start, min(start + m(100), line.length())).min()
                fall = line.at(start).value - low.value
                if fall > worst:
                    worst, top = fall, start
    return Measured(worst).at(line.at(top).at)
