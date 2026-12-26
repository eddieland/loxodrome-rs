from loxodrome.rules import AtLeast, Example, Measured, draw, fails, rule
from loxodrome.rules.rule import Drawn

from tests.garden.kinds import Bed


@rule("bed.size", version=1, limit=AtLeast("min_size_dm2"))
def bed_size(bed: Bed) -> Measured:
    """The bed has planting room around the pond."""
    return Measured(round(bed.soil.square_meters() * 100))


def _bed(east: float) -> Drawn:
    shell = [[0, 0], [4, 0], [4, 4], [0, 4]]
    pond = [[1, 1], [east, 1], [east, 3], [1, 3]]
    return draw(Bed, "B", soil={"shell": shell, "holes": [pond]})


EXAMPLES = [
    Example("Two square meters of water", [_bed(2)]),
    Example("One square decimeter too little soil", [_bed(2.005)], fails("B", 1399, at=(0, 0))),
    Example("The hole takes a quarter", [_bed(3)], fails("B", 1200, at=(0, 0))),
]
