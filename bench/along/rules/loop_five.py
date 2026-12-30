from loxodrome.rules import AtMost, Length, Measured, meters, mm, rule

from bench.along.kinds import Stream


@rule(
    "loop.five",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def loop_five(stream: Stream) -> Measured:
    """Least, greatest, mean, share below two meters and fastest change."""
    left, right = stream.left, stream.right
    least = meters(1e5)
    at = left[0].start()
    greatest = mm(0)
    total, length, below, rate = 0.0, 0.0, 0.0, 0.0
    previous, before = at, mm(0)
    for line in left:
        for place in line.places():
            value = meters(1e5)
            for other in right:
                value = min(value, place.distance_to(other.nearest(place)))
            if value + mm(1) < least:
                least, at = value, place
            greatest = max(greatest, value)
            step = previous.distance_to(place).count("m")
            if step > 0:
                a, b = before.count("m"), value.count("m")
                length += step
                total += step * (a + b) / 2
                rate = max(rate, abs(a - b) / step)
                if max(a, b) < 2:
                    below += step
                elif min(a, b) < 2:
                    below += step * (2 - min(a, b)) / abs(a - b)
            previous, before = place, value
    return Measured(least + greatest + meters(total / length + below / length + rate)).at(at)
