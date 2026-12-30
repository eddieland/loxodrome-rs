from loxodrome.rules import AtMost, Example, Measured, draw, fails, is_drawn, meters, near_drawn, rule

from tests.survey.kinds import Bench


@rule("bench.drawn", version=1, limit=AtMost("max_nearby"), reach=meters(1))
def bench_drawn(bench: Bench) -> Measured:
    """Count other surveyed benches within a metre."""
    if not is_drawn(bench):
        return Measured.nothing()
    return Measured(len(near_drawn(Bench, bench, meters(1))))


A = draw(Bench, "A", [(0, 0)])
B = draw(Bench, "B", [(0.5, 0)])
C = draw(Bench, "C")
EXAMPLES = [
    Example("One surveyed", [A, C]),
    Example("Two close", [A, B, C], fails("A", 1, at=(0, 0)), fails("B", 1, at=(0.5, 0))),
]
