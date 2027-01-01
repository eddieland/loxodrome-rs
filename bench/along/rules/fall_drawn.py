from loxodrome.rules import AtMost, Length, Measured, heights, m, mm, rule

from bench.along.kinds import Stream


@rule(
    "fall.drawn",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def fall_drawn(stream: Stream) -> Measured:
    """Wrong on purpose. End at the first drawn place at least five meters on."""
    spots = heights(stream.left).readings()
    end = 0
    worst, at = mm(0), spots[0].at
    for start in spots:
        while end < len(spots) and spots[end].after < start.after + m(5):
            end += 1
        if end == len(spots):
            break
        fall = start.value - spots[end].value
        if fall > worst:
            worst, at = fall, start.at
    return Measured(worst).at(at)
