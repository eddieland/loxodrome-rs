from loxodrome.rules import AtLeast, Example, Length, Measured, draw, emit, fails, meters, mm, near, rule

from bench.camp.kinds import Fire, Tent


@rule(
    "tent.fire",
    version=2,
    severity="error",
    reach=meters(10),
    horizon=meters(10),
    limit=AtLeast("min_room_mm", Length, value=5000, why="Sparks fly this far in the wind."),
)
def tent_fire(tent: Tent) -> Measured:
    """Every fire keeps its distance from a tent."""
    for fire in near(Fire, tent, meters(10)):
        emit(fire, Measured(tent.distance_to(fire)).show(fire=fire.place()))
    return Measured.nothing()


TENT = draw(Tent, "T", [(0, 0)])
EXAMPLES = [
    Example("Far enough", [TENT, draw(Fire, "F", [(6, 0)])]),
    Example("Sparks", [TENT, draw(Fire, "F", [(4, 0)])], fails("T@F", mm(4000), at=(0, 0), fire=(4, 0))),
]
