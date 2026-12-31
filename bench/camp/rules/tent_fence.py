from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Fence, Tent


@rule(
    "tent.fence",
    version=1,
    severity="info",
    reach=meters(2),
    horizon=meters(2),
    limit=AtLeast("min_room_mm", Length, value=500, why="Cows lean over."),
)
def tent_fence(tent: Tent) -> Measured:
    """No tent leans on the fence."""
    for fence in near(Fence, tent, meters(2)):
        return Measured(tent.distance_to(fence)).at(fence.nearest(tent.place()))
    return Measured.nothing()


TENT = draw(Tent, "T", [(0, 0)])
EXAMPLES = [
    Example("Free", [TENT, draw(Fence, "F", [(-1, 1), (1, 1)])]),
    Example("Leaning", [TENT, draw(Fence, "F", [(-1, 0.2), (1, 0.2)])], fails("T", mm(200), at=(0, 0.2))),
]
