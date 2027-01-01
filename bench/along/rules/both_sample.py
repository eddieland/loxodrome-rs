from loxodrome.rules import AtMost, Length, Measured, heights, mm, paired_gap, rule

from bench.along.kinds import Stream


@rule(
    "both.sample",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def both_sample(stream: Stream) -> Measured:
    """Sample width and local slope at midpoints, without taking a one-meter window."""
    width = paired_gap(stream.left, stream.right)
    line = heights(stream.left)
    longest, run, before = mm(0), mm(0), mm(0)
    for spot in width.readings():
        half = (before + spot.after) / 2
        if spot.after > before:
            if width.at(half).value < mm(900) and line.rate_at(half) < -0.06:
                run = run + (spot.after - before)
            else:
                run = mm(0)
        longest = max(longest, run)
        before = spot.after
    return Measured(longest)
