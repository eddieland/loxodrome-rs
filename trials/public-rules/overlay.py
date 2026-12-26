"""The part of QG09 that has to run before opening a Loxodrome map."""

from collections.abc import Iterable
from typing import Any

from shapely import Polygon, get_parts, union_all
from shapely.errors import GEOSException


def coverage(polygons: Iterable[Polygon | None], masks: Iterable[Polygon] = ()) -> dict[str, list[dict[str, Any]]]:
    """Supply one subject per bounded void, or a subject without a gap when overlay was unavailable."""
    inputs = list(polygons)
    missing = {"coverage": [{"id": "incomplete", "at": [[0, 0]], "masks": []}]}
    if any(p is None for p in inputs):
        return missing
    try:
        merged = union_all(inputs)
        if not merged.is_valid:
            return missing
        # Subtract all occupied land, including any islands inside another part's holes.
        holes = [Polygon(ring) for part in get_parts(merged) for ring in part.interiors]
        voids = union_all(holes).difference(merged)
        if not voids.is_valid:
            return missing
    except GEOSException:
        return missing

    rows: dict[str, list[dict[str, Any]]] = {"coverage": [], "region": [], "chain": [], "vertex": []}

    def ring(coords: Iterable[tuple[float, float]]) -> str:
        name = f"c{len(rows['chain'])}"
        vertices = []
        for x, y in list(coords)[:-1]:
            key = f"v{len(rows['vertex'])}"
            rows["vertex"].append({"id": key, "x_m": x, "y_m": y})
            vertices.append(key)
        rows["chain"].append({"id": name, "vertices": vertices})
        return name

    def area(p: Polygon) -> str:
        name = f"a{len(rows['region'])}"
        rows["region"].append(
            {
                "id": name,
                "valid": p.is_valid,
                "shell": ring(p.exterior.coords),
                "holes": [ring(h.coords) for h in p.interiors],
            }
        )
        return name

    permissions = [area(p) for p in masks if not p.is_empty]
    for i, face in enumerate(get_parts(voids)):
        if not face.is_empty and face.area > 0 and face.boundary.intersects(merged):
            x, y = face.representative_point().coords[0]
            rows["coverage"].append(
                {"id": f"gap{i}", "at": [[round(y * 9000), round(x * 9000)]], "gap": area(face), "masks": permissions}
            )
    return rows
