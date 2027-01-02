from loxodrome.rules import AtMost, Length, Measured, heights, m, mm, rule

from bench.along.kinds import Stream


@rule(
    "fall.over",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def fall_over(stream: Stream) -> Measured:
    """Greatest fall over exactly five meters."""
    line = heights(stream.left)
    last = line.length() - m(5)
    worst, top = line.at(mm(0)).value - line.at(m(5)).value, mm(0)
    for bend in line.readings():
        for start in (bend.after, bend.after - m(5)):
            if mm(0) <= start <= last:
                fall = line.at(start).value - line.at(start + m(5)).value
                if fall > worst:
                    worst, top = fall, start
    return Measured(worst).at(line.at(top).at)
