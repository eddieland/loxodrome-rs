from loxodrome.rules import AtMost, Length, Measured, meters, mm, rule

from bench.along.kinds import Stream


@rule(
    "loop.one",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def loop_one(stream: Stream) -> Measured:
    """The least gap between two banks."""
    left, right = stream.left, stream.right
    least = meters(1e5)
    at = left[0].start()
    for line in left:
        for place in line.places():
            value = meters(1e5)
            for other in right:
                value = min(value, place.distance_to(other.nearest(place)))
            if value + mm(1) < least:
                least, at = value, place
    return Measured(least).at(at)
