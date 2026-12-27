"""Print the SVG centre lines for the salmon marks. No artwork is rewritten."""

from math import atan, ceil, copysign, cos, pi, radians, sin, sinh, tan

# Pole x, y, equator radius, starting angle on paper, bearing east of north,
# longitude swept (degrees). The small cuts use a 32-unit drawing grid.
MARKS = {
    "wake": (117, 119, 90, 197, 79, 455),
    "bend": (107, 92, 82, 61, -82, 239),
    "scout": (120, 98, 34, 98, -76, 317),
}
SMALL = {
    "wake": (18, 19.5, 13.4, 195, 79, 429),
    "bend": (17, 15, 13, 61, -82, 239),
    "scout": (19.6, 13.5, 6.4, 74, -76, 273),
}
SKETCHES = [
    (113, 108, 96, 213, 78, 438),
    (106, 96, 84, 30, -84, 260),
    (110, 103, 51, 76, -73, 345),
    (98, 86, 98, 87, -73, 300),
    (100, 99, 88, 19, 68, 268),
    (67, 124, 52, 275, 74, 295),
    (103, 113, 88, 192, 76, 330),
    (118, 87, 79, 167, 71, 210),
    (96, 98, 84, 140, -71, 349),
    (123, 98, 72, 206, 76, 335),
    (104, 105, 80, 85, 77, 323),
    (78, 77, 73, 43, 71, 245),
]


def course(
    x: float, y: float, radius: float, start_deg: float, bearing_deg: float, sweep_deg: float, step_deg: int = 30
) -> str:
    """Project an equator-to-north rhumb line stereographically from the south pole."""
    east = copysign(1, bearing_deg)
    slope = tan(radians(bearing_deg))

    def sample(t: float) -> tuple[complex, complex]:
        # On a sphere, longitude = tan(bearing) * asinh(tan(latitude)).
        longitude = east * t
        latitude = atan(sinh(longitude / slope))
        r = radius * tan(pi / 4 - latitude / 2)
        angle = radians(start_deg) - longitude  # SVG y increases downwards.
        offset = r * complex(cos(angle), sin(angle))
        # Projected r is proportional to exp(-longitude / slope).
        return complex(x, y) + offset, offset * complex(-east / slope, -east)

    def pair(point: complex) -> str:
        return f"{round(point.real, 1):g} {round(point.imag, 1):g}"

    # Cubic Hermite segments match both projected positions and tangents.
    count = ceil(sweep_deg / step_deg)
    h = radians(sweep_deg) / count
    a, da = sample(0)
    start = pair(a)
    controls: list[str] = []
    for i in range(1, count + 1):
        b, db = sample(i * h)
        controls.extend((pair(a + da * h / 3), pair(b - db * h / 3), pair(b)))
        a, da = b, db
    return f"M{start}C" + " ".join(controls)


if __name__ == "__main__":
    for name, args in MARKS.items():
        print(name, course(*args))
        print(name, "small", course(*SMALL[name], step_deg=60))
    for index, args in enumerate(SKETCHES, 1):
        print(index, course(*args))
