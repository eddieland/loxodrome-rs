from loxodrome.rules import AtMost, Example, Measured, NoVerdict, draw, fails, meters, near, no_verdict, rule

from tests.survey.kinds import Bench, Lawn


@rule("bench.lawn", version=1, limit=AtMost("max_lawns"), reach=meters(1))
def bench_lawn(bench: Bench) -> Measured:
    """Keep benches off lawns."""
    if not bench.knows(Bench.geometry):
        raise NoVerdict("missing_value", bench)
    if bench.geometry is None:
        return Measured.nothing()
    spot = bench.place()
    count = 0
    for lawn in near(Lawn, spot, meters(1)):
        if lawn.holds(spot):
            count += 1
    return Measured(count).at(spot)


B = draw(Bench, "B", [(0, 0)])
L = draw(Lawn, "L", [(-1, -1), (1, -1), (0, 1)])
EXAMPLES = [
    Example("Outside", [draw(Bench, "B", [(2, 0)]), L]),
    Example("Inside", [B, L], fails("B", 1, at=(0, 0))),
    Example("No survey", [draw(Bench, "B")], no_verdict("B", "missing_value")),
    Example("No location", [draw(Bench, "B", geometry=None)]),
    Example("Known breach", [B, L, draw(Lawn, "M")], fails("B", 1, at=(0, 0))),
    Example("Unknown extent", [B, draw(Lawn, "M")], no_verdict("B", "missing_value")),
]
